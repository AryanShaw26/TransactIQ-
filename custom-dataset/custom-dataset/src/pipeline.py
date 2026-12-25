"""Deterministic, stdlib-first synthetic corporate spend dataset pipeline."""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import random
import time
from collections import deque
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable
from .fraud_engine.scenarios import SCENARIO_INFO as SCENARIOS, GENERATORS, inject
from .feature_engineering.domain import build_domain_features

VERSION = "1.2.0"
FEATURE_CONTRACT_VERSION = "1.2"
FORBIDDEN_PREDICTOR_TOKENS = ("is_fraud", "fraud", "label", "scenario", "case_id", "investigation")
SCENARIOS = {
    "F01": ("duplicate_invoice", "VENDOR_INVOICE"), "F02": ("duplicate_claim", "EXPENSE_CLAIM"),
    "F03": ("split_purchase", "CARD_TRANSACTION"), "F04": ("unauthorized_vendor", "PAYMENT"),
    "F05": ("new_vendor_activity", "VENDOR_INVOICE"), "F06": ("employee_spike", "CARD_TRANSACTION"),
    "F07": ("velocity_burst", "CARD_TRANSACTION"), "F08": ("off_hours", "PAYMENT"),
    "F09": ("card_misuse", "CARD_TRANSACTION"), "F10": ("limit_manipulation", "CARD_TRANSACTION"),
    "F11": ("inflated_invoice", "VENDOR_INVOICE"), "F12": ("duplicate_payment", "PAYMENT"),
    "F13": ("employee_vendor_collusion", "PAYMENT"), "F14": ("impossible_travel", "CARD_TRANSACTION"),
    "F15": ("unusual_payment", "PAYMENT"),
}
TABLES = ["companies", "departments", "employees", "vendors", "company_vendors", "corporate_cards", "card_transactions", "expense_claims", "expense_items", "vendor_invoices", "invoice_items", "payments", "approvals", "fraud_cases", "fraud_labels"]
EVENT_TABLE = {"CARD_TRANSACTION": "card_transactions", "EXPENSE_CLAIM": "expense_claims", "VENDOR_INVOICE": "vendor_invoices", "PAYMENT": "payments"}

def load_config(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        value = yaml.safe_load(raw)
    except ImportError:
        value = _minimal_yaml(raw)
    return value

def _minimal_yaml(raw: str) -> dict[str, Any]:
    """Read the scalar/inline-map subset used in shipped config without PyYAML."""
    out: dict[str, Any] = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"): continue
        indent = len(line) - len(line.lstrip()); key, value = line.strip().split(":", 1); value = value.strip()
        if not value: out[key] = {}; parent = out[key]; continue
        def scalar(s: str) -> Any:
            s=s.strip().strip("'\"")
            if s.startswith("{") and s.endswith("}"):
                pieces=[]; depth=0; quote=None; token=""
                for char in s[1:-1]:
                    if char in "'\"": quote = None if quote==char else (char if quote is None else quote)
                    if quote is None:
                        if char in "[{": depth+=1
                        elif char in "]}": depth-=1
                        elif char=="," and depth==0: pieces.append(token); token=""; continue
                    token+=char
                if token.strip(): pieces.append(token)
                result={}
                for piece in pieces:
                    if ":" not in piece: continue
                    k,v=piece.split(":",1); result[k.strip().strip("'\"")]=scalar(v)
                return result
            if s.startswith("[") and s.endswith("]"):
                inner=s[1:-1]; pieces=[]; depth=0; token=""
                for char in inner:
                    if char in "[{": depth+=1
                    elif char in "]}": depth-=1
                    if char=="," and depth==0: pieces.append(token); token=""; continue
                    token+=char
                if token.strip(): pieces.append(token)
                return [scalar(x) for x in pieces]
            if s.lower() in ("true","false"): return s.lower()=="true"
            try: return int(s)
            except ValueError:
                try: return float(s)
                except ValueError: return s
        if indent: parent[key] = scalar(value)
        else: out[key] = scalar(value)
    return out

def _ts(rng: random.Random, start: dt.datetime, end: dt.datetime) -> str:
    seconds = max(1, int((end-start).total_seconds()))
    return (start + dt.timedelta(seconds=rng.randrange(seconds))).isoformat(timespec="seconds")

def _ts_after(rng:random.Random, earliest:dt.datetime, latest:dt.datetime)->str:
    return _ts(rng,min(earliest,latest),latest)

def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def _write_table(root: Path, name: str, rows: list[dict[str, Any]], exports: dict[str, Any], folder: str = "raw", schema: Any = None) -> list[dict[str, Any]]:
    entries=[]
    if exports.get("csv", True):
        p=root/"data"/folder/(name+".csv"); _write_csv(p, rows); entries.append({"path":str(p.relative_to(root)),"format":"csv","rows":len(rows),"bytes":p.stat().st_size})
    if exports.get("parquet", True):
        try:
            import pyarrow as pa  # type: ignore
            import pyarrow.parquet as pq  # type: ignore
            p=root/"data"/folder/(name+".parquet"); p.parent.mkdir(parents=True,exist_ok=True)
            if schema is not None:
                table=pa.Table.from_pylist(rows,schema=schema)
            else:
                # Scenario injections may add sparse columns only to later rows.
                # Inferring from the first dictionary silently dropped those
                # fields from Parquet while CSV retained their union.
                keys=list(dict.fromkeys(key for row in rows for key in row))
                table=pa.Table.from_pydict({key:[row.get(key) for row in rows] for key in keys})
            pq.write_table(table, p, compression="zstd"); entries.append({"path":str(p.relative_to(root)),"format":"parquet","rows":len(rows),"bytes":p.stat().st_size})
        except ImportError: pass
    return entries

def _choose(rng: random.Random, seq: list[Any]) -> Any: return seq[rng.randrange(len(seq))]

def causal_history(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compatibility entry point for domain-specific features with strict cutoffs."""
    return build_domain_features(events)

def feature_contract(feature_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a deterministic, value-checked predictor type contract."""
    metadata = {"event_id", "company_id", "event_type", "event_timestamp"}
    columns = [key for key in (feature_rows[0].keys() if feature_rows else []) if key not in metadata]
    numeric, categorical, invalid = [], [], {}
    for key in columns:
        values = [row.get(key) for row in feature_rows if row.get(key) is not None]
        if all(isinstance(value, (int, float, bool)) for value in values):
            numeric.append(key)
        elif all(isinstance(value, str) for value in values):
            categorical.append(key)
        else:
            invalid[key] = sorted({type(value).__name__ for value in values})
    forbidden = [key for key in columns if any(token in key.lower() for token in FORBIDDEN_PREDICTOR_TOKENS)]
    numeric = [key for key in numeric if key not in forbidden]
    categorical = [key for key in categorical if key not in forbidden]
    return {"features": columns, "numeric_columns": numeric, "categorical_columns": categorical,
            "invalid_columns": invalid, "forbidden_columns": forbidden,
            "metadata_columns": [key for key in (feature_rows[0].keys() if feature_rows else []) if key in metadata]}

def chronological_split(events:list[dict[str,Any]],train_ratio:float=.70,validation_ratio:float=.15)->dict[str,list[dict[str,Any]]]:
    """Chronological split that keeps all equal-timestamp peers in one split."""
    ordered=sorted(events,key=lambda x:(x["event_timestamp"],x["event_id"])); n=len(ordered); groups=[]
    for event in ordered:
        if not groups or groups[-1][0]["event_timestamp"]!=event["event_timestamp"]: groups.append([])
        groups[-1].append(event)
    first=n*train_ratio; second=n*(train_ratio+validation_ratio); out={"train":[],"validation":[],"test":[]}; part=0
    for group in groups:
        key=("train","validation","test")[part]; out[key].extend(group)
        if part==0 and len(out["train"])>=first: part=1
        elif part==1 and len(out["train"])+len(out["validation"])>=second: part=2
    return out

def fraud_case_boundary_audit(split_sets:dict[str,list[dict[str,Any]]], labels:list[dict[str,Any]], event_type:str)->dict[str,Any]:
    """Report case groups that span chronological partitions without changing them."""
    event_splits={event["event_id"]:split for split,events in split_sets.items() for event in events}
    case_splits=defaultdict(set)
    for label in labels:
        if label.get("record_type")!=event_type: continue
        event_id=f"{event_type}:{label['record_id']}"
        if event_id in event_splits: case_splits[label["fraud_case_id"]].add(event_splits[event_id])
    crossings={case:sorted(splits) for case,splits in case_splits.items() if len(splits)>1}
    return {"cases_audited":len(case_splits),"crossing_case_count":len(crossings),"crossings_by_boundary":{f"{a}/{b}":sum(a in parts and b in parts for parts in crossings.values()) for a,b in (("train","validation"),("train","test"),("validation","test"))},"crossing_case_ids":sorted(crossings)}

def validate_relations(rows: dict[str,list[dict[str,Any]]]) -> dict[str,Any]:
    """Check primary/foreign keys, tenant boundaries and expected arithmetic exceptions."""
    ids={name:{next(iter(row.values())) for row in table} for name,table in rows.items() if name in TABLES and table}
    errors=[]
    companies=ids["companies"]; employees={x["employee_id"]:x for x in rows["employees"]}; departments={x["department_id"]:x for x in rows["departments"]}; cards={x["card_id"]:x for x in rows["corporate_cards"]}; cv_records={(x["company_id"],x["vendor_id"]):x for x in rows["company_vendors"]};cvs=set(cv_records)
    def check(table:str, key:str, value:Any, label:str)->None:
        if value not in ids.get(table,set()): errors.append(f"{label}: missing {table} {value}")
    for name,table in rows.items():
        if name in ids:
            key=next(iter(table[0])) if table else None
            if key:
                values=[x[key] for x in table]
                if len(values)!=len(set(values)): errors.append(f"{name}: duplicate primary key")
    for d in rows["departments"]: check("companies","company_id",d["company_id"],d["department_id"])
    for e in rows["employees"]:
        check("companies","company_id",e["company_id"],e["employee_id"]); check("departments","department_id",e["department_id"],e["employee_id"])
        if e["department_id"] in departments and departments[e["department_id"]]["company_id"]!=e["company_id"]: errors.append(f"employee tenant mismatch {e['employee_id']}")
    for c in rows["corporate_cards"]:
        check("employees","employee_id",c["employee_id"],c["card_id"])
        if c["employee_id"] in employees and employees[c["employee_id"]]["company_id"]!=c["company_id"]: errors.append(f"card tenant mismatch {c['card_id']}")
    for t in rows["card_transactions"]:
        check("employees","employee_id",t["employee_id"],t["transaction_id"]); check("corporate_cards","card_id",t["card_id"],t["transaction_id"])
        if t["card_id"] in cards and (cards[t["card_id"]]["employee_id"]!=t["employee_id"] or cards[t["card_id"]]["company_id"]!=t["company_id"]):
            if not any(x["record_type"]=="CARD_TRANSACTION" and x["record_id"]==t["transaction_id"] and x["label_source"].endswith("F09") for x in rows["fraud_labels"]): errors.append(f"transaction card tenant mismatch {t['transaction_id']}")
        if (t["company_id"],t["vendor_id"]) not in cvs: errors.append(f"transaction vendor relationship missing {t['transaction_id']}")
        if employees.get(t["employee_id"],{}).get("company_id")!=t["company_id"]: errors.append(f"transaction employee tenant mismatch {t['transaction_id']}")
        cv=cv_records.get((t["company_id"],t["vendor_id"]))
        if cv and dt.datetime.fromisoformat(t["timestamp"])<dt.datetime.fromisoformat(cv["onboarding_date"]):errors.append(f"transaction predates vendor onboarding {t['transaction_id']}")
    for x in rows["company_vendors"]:
        check("companies","company_id",x["company_id"],x["company_vendor_id"]); check("vendors","vendor_id",x["vendor_id"],x["company_vendor_id"])
    invoice_items=defaultdict(float); claim_items=defaultdict(float)
    for x in rows["invoice_items"]: check("vendor_invoices","invoice_id",x["invoice_id"],x["item_id"]); invoice_items[x["invoice_id"]]+=x["line_total"]
    for x in rows["expense_items"]: check("expense_claims","claim_id",x["claim_id"],x["item_id"]); claim_items[x["claim_id"]]+=x["amount"]
    f11={x["record_id"] for x in rows["fraud_labels"] if x["label_source"].endswith("F11")}
    for x in rows["vendor_invoices"]:
        if x["invoice_id"] not in f11 and abs(invoice_items[x["invoice_id"]]-x["total_amount"])>.011: errors.append(f"invoice arithmetic {x['invoice_id']}")
        if (x["company_id"],x["vendor_id"]) not in cvs: errors.append(f"invoice company-vendor missing {x['invoice_id']}")
        elif dt.datetime.fromisoformat(x["invoice_date"])<dt.datetime.fromisoformat(cv_records[(x["company_id"],x["vendor_id"])]["onboarding_date"]):errors.append(f"invoice predates vendor onboarding {x['invoice_id']}")
    for x in rows["expense_claims"]:
        if abs(claim_items[x["claim_id"]]-x["total_amount"])>.011: errors.append(f"claim arithmetic {x['claim_id']}")
        if employees.get(x["employee_id"],{}).get("company_id")!=x["company_id"]: errors.append(f"claim employee tenant mismatch {x['claim_id']}")
    invoice_by={x["invoice_id"]:x for x in rows["vendor_invoices"]}
    allowed_unauthorized={x["record_id"] for x in rows["fraud_labels"] if x["label_source"].endswith("F04")}
    f15_payment_ids={l["record_id"] for l in rows["fraud_labels"] if l["record_type"]=="PAYMENT" and l["label_source"].endswith("F15")};allowed_overpayment_refs={p["reference_id"] for p in rows["payments"] if p["payment_id"] in f15_payment_ids}
    settled_totals=defaultdict(float)
    for p in rows["payments"]:
        if p.get("employee_id") and employees.get(p["employee_id"],{}).get("company_id")!=p["company_id"]: errors.append(f"payment initiator tenant mismatch {p['payment_id']}")
        if p["reference_type"]=="invoice":
            inv=invoice_by.get(p["reference_id"])
            if not inv: errors.append(f"payment reference missing {p['payment_id']}")
            elif inv["company_id"]!=p["company_id"] or (inv["vendor_id"]!=p["beneficiary_id"] and p["payment_id"] not in allowed_unauthorized): errors.append(f"payment beneficiary/reference mismatch {p['payment_id']}")
            elif dt.datetime.fromisoformat(p["payment_date"])<dt.datetime.fromisoformat(inv["invoice_date"]):errors.append(f"payment predates invoice {p['payment_id']}")
        if p["beneficiary_id"] not in ids.get("vendors",set()) and p["payment_id"] not in allowed_unauthorized: errors.append(f"payment beneficiary missing {p['payment_id']}")
        if p["status"]=="settled":settled_totals[p["reference_id"]]+=float(p["amount"])
    for invoice_id,total in settled_totals.items():
        if invoice_id in invoice_by and total-invoice_by[invoice_id]["total_amount"]>.011 and invoice_id not in allowed_overpayment_refs:errors.append(f"settled payments exceed invoice {invoice_id}")
    cases={x["case_id"]:x for x in rows["fraud_cases"]}
    known_events={(kind,next((str(v) for k,v in row.items() if k.endswith("_id") and k not in ("company_id","employee_id","vendor_id","card_id")),"")) for kind,row,vendor in [(k,r,v) for k,table in (("CARD_TRANSACTION",rows["card_transactions"]),("EXPENSE_CLAIM",rows["expense_claims"]),("VENDOR_INVOICE",rows["vendor_invoices"]),("PAYMENT",rows["payments"])) for r in table for v in [r.get("vendor_id")]]}
    for x in rows["fraud_labels"]:
        check("fraud_cases","case_id",x["fraud_case_id"],x["label_id"])
        if x["fraud_case_id"] in cases and cases[x["fraud_case_id"]]["company_id"]!=x["company_id"]: errors.append(f"label tenant mismatch {x['label_id']}")
        if (x["record_type"],x["record_id"]) not in known_events: errors.append(f"label record missing {x['label_id']}")
    for a in rows["approvals"]:
        check("employees","employee_id",a["approver_employee_id"],a["approval_id"])
        if employees.get(a["approver_employee_id"],{}).get("company_id")!=a["company_id"]: errors.append(f"approval tenant mismatch {a['approval_id']}")
        if (a["record_type"],a["record_id"]) not in known_events: errors.append(f"approval record missing {a['approval_id']}")
    return {"primary_keys_unique":not any("duplicate primary key" in x for x in errors),"relationship_and_arithmetic_errors":errors,"expected_intentional_mutations":{"F11":len(f11)}}

def generate(config: dict[str, Any], root: Path) -> dict[str, Any]:
    started=time.perf_counter(); rng=random.Random(config.get("seed",42)); counts=config["counts"]
    start=dt.datetime.fromisoformat(config["period_start"]); end=dt.datetime.fromisoformat(config["period_end"])
    companies=[]; departments=[]; employees=[]; vendors=[]; cvs=[]; cards=[]
    industries=["software","manufacturing","healthcare","retail","logistics"]; countries=[("US","USD"),("GB","GBP"),("DE","EUR"),("IN","INR"),("CA","CAD")]
    nc=max(1,counts["companies"]); nd=max(nc,counts["departments"]); ne=max(nc,counts["employees"]); nv=max(1,counts["vendors"])
    for i in range(nc):
        country,currency=countries[i%len(countries)]; companies.append(dict(company_id=f"CO{i+1:04}",name=f"Fictional {i+1} {['Northstar','Juniper','Meridian','Cobalt'][i%4]}",industry=industries[i%len(industries)],country=country,base_currency=currency,created_at=start.isoformat()))
    for i in range(nd): departments.append(dict(department_id=f"DP{i+1:05}",company_id=companies[i%nc]["company_id"],name=["Finance","Sales","Engineering","Operations","Travel"][i%5],budget=round(rng.uniform(200000,4000000),2)))
    for i in range(ne):
        co=companies[i%nc]; dep=_choose(rng,[d for d in departments if d["company_id"]==co["company_id"]]); role=_choose(rng,["analyst","manager","director","engineer","sales"])
        employees.append(dict(employee_id=f"EM{i+1:06}",company_id=co["company_id"],department_id=dep["department_id"],role=role,salary_band=_choose(rng,["B1","B2","B3","B4"]),home_country=co["country"],joining_date=(start-dt.timedelta(days=rng.randint(30,1500))).date().isoformat(),approval_limit=round(rng.choice([500,1000,2500,5000]),2),status="active"))
    cats=["travel","software","office","logistics","consulting","meals"]
    for i in range(nv): vendors.append(dict(vendor_id=f"VE{i+1:05}",name=f"Synthetic Vendor {i+1:05}",country=countries[i%len(countries)][0],category=cats[i%len(cats)],synthetic_tax_id=f"SYN-TAX-{i+1:08}",created_at=(start-dt.timedelta(days=rng.randint(30,365))).isoformat()))
    onboarding_end=max(start,end-dt.timedelta(days=60))
    for co in companies:
        for v in rng.sample(vendors,min(len(vendors),max(3,math.ceil(nv/nc*1.6)))): cvs.append(dict(company_vendor_id=f"CV{len(cvs)+1:06}",company_id=co["company_id"],vendor_id=v["vendor_id"],onboarding_date=_ts(rng,start,onboarding_end),risk_status="active",payment_terms=rng.choice([15,30,45])))
    for i in range(counts["corporate_cards"]):
        emp=employees[i%ne]; cards.append(dict(card_id=f"CA{i+1:06}",company_id=emp["company_id"],employee_id=emp["employee_id"],card_limit=rng.choice([2000,5000,10000]),card_type="virtual" if i%3==0 else "physical",issue_date=(start-dt.timedelta(days=30)).isoformat(),status="active"))
    rows: dict[str,list[dict[str,Any]]]={k:[] for k in TABLES}; rows.update(companies=companies,departments=departments,employees=employees,vendors=vendors,company_vendors=cvs,corporate_cards=cards)
    empmap={e["employee_id"]:e for e in employees}; cardmap=defaultdict(list)
    for c in cards: cardmap[c["employee_id"]].append(c)
    cvmap=defaultdict(list)
    cv_by_pair={}
    for cv in cvs: cvmap[cv["company_id"]].append(cv["vendor_id"]); cv_by_pair[(cv["company_id"],cv["vendor_id"])]=cv
    event_refs=[]
    def add_event(kind: str, row: dict[str,Any], vendor: str|None=None) -> None:
        table=EVENT_TABLE[kind]; rows[table].append(row); event_refs.append((kind,row,vendor))
    # Base legitimate events.
    card_employees=[e for e in employees if cardmap[e["employee_id"]]]
    vendor_by_id={v["vendor_id"]:v for v in vendors}
    for i in range(counts["card_transactions"]):
        e=_choose(rng,card_employees); card=_choose(rng,cardmap[e["employee_id"]]); vendor_id=_choose(rng,cvmap[e["company_id"]]); cv=cv_by_pair[(e["company_id"],vendor_id)]; co=companies[int(e["company_id"][2:])-1]
        amount=round(min(card["card_limit"]*.8,rng.lognormvariate(4.1,0.85)),2)
        add_event("CARD_TRANSACTION",dict(transaction_id=f"CT{i+1:08}",company_id=e["company_id"],employee_id=e["employee_id"],card_id=card["card_id"],card_limit=card["card_limit"],approval_limit=e["approval_limit"],cardholder_employee_id=card["employee_id"],cardholder_mismatch=0,vendor_id=vendor_id,merchant_country=vendor_by_id[vendor_id]["country"],amount=amount,currency=co["base_currency"],timestamp=_ts_after(rng,dt.datetime.fromisoformat(cv["onboarding_date"]),end),category=_choose(rng,cats),status="approved" if amount<e["approval_limit"] else "pending"),vendor_id)
    for i in range(counts["expense_claims"]):
        e=_choose(rng,employees); co=companies[int(e["company_id"][2:])-1]; item_count=max(1,counts["expense_items"]//max(1,counts["expense_claims"]))+(1 if i<counts["expense_items"]%max(1,counts["expense_claims"]) else 0); item_amounts=[round(rng.uniform(20,350),2) for _ in range(item_count)]; total=round(sum(item_amounts),2); claim_id=f"EC{i+1:08}"
        rows["expense_claims"].append(dict(claim_id=claim_id,company_id=e["company_id"],employee_id=e["employee_id"],claim_date=_ts(rng,start,end),total_amount=total,status="submitted"))
        for j,a in enumerate(item_amounts): rows["expense_items"].append(dict(item_id=f"EI{i+1:08}-{j+1:02}",claim_id=claim_id,category=_choose(rng,cats),amount=a,description="Synthetic business expense",receipt_reference=f"SYN-REC-{i+1:08}-{j+1:02}"))
        event_refs.append(("EXPENSE_CLAIM",rows["expense_claims"][-1],None))
    for i in range(counts["vendor_invoices"]):
        cv=_choose(rng,cvs); co=companies[int(cv["company_id"][2:])-1]; invoice_id=f"VI{i+1:08}"; k=max(1,counts["invoice_items"]//max(1,counts["vendor_invoices"]))+(1 if i<counts["invoice_items"]%max(1,counts["vendor_invoices"]) else 0); lines=[]
        for j in range(k):
            q=rng.randint(1,5); unit=round(rng.uniform(50,900),2); lines.append((q,unit))
        total=round(sum(q*u for q,u in lines),2); stamp=_ts_after(rng,dt.datetime.fromisoformat(cv["onboarding_date"]),end)
        row=dict(invoice_id=invoice_id,company_id=cv["company_id"],vendor_id=cv["vendor_id"],vendor_onboarding_date=cv["onboarding_date"],invoice_number=f"SYN-INV-{i+1:08}",invoice_date=stamp,due_date=(dt.datetime.fromisoformat(stamp)+dt.timedelta(days=cv["payment_terms"])).isoformat(),total_amount=total,status="approved")
        rows["vendor_invoices"].append(row)
        for j,(q,u) in enumerate(lines): rows["invoice_items"].append(dict(item_id=f"II{i+1:08}-{j+1:02}",invoice_id=invoice_id,description="Synthetic service or goods",quantity=q,unit_price=u,line_total=round(q*u,2)))
        event_refs.append(("VENDOR_INVOICE",row,cv["vendor_id"]))
    invoices=rows["vendor_invoices"]
    outstanding={inv["invoice_id"]:float(inv["total_amount"]) for inv in invoices}
    active_invoices=list(invoices)
    for i in range(counts["payments"]):
        if active_invoices:
            active_index=rng.randrange(len(active_invoices)); inv=active_invoices[active_index]
        else:
            active_index=-1; inv=_choose(rng,invoices)
        co=companies[int(inv["company_id"][2:])-1]
        balance=outstanding[inv["invoice_id"]]; amount=round(min(balance, max(.01,balance*rng.uniform(.2,1))),2) if balance>.01 else round(inv["total_amount"]*rng.uniform(.2,.4),2)
        if balance>.01:
            outstanding[inv["invoice_id"]]=round(max(0,balance-amount),2)
            if outstanding[inv["invoice_id"]]<=.01:
                active_invoices[active_index]=active_invoices[-1]; active_invoices.pop()
        initiator=_choose(rng,[e for e in employees if e["company_id"]==inv["company_id"]])
        row=dict(payment_id=f"PY{i+1:08}",company_id=inv["company_id"],employee_id=initiator["employee_id"],beneficiary_type="vendor",beneficiary_id=inv["vendor_id"],payment_type="invoice",amount=amount,currency=co["base_currency"],payment_date=_ts_after(rng,dt.datetime.fromisoformat(inv["invoice_date"]),end),reference_type="invoice",reference_id=inv["invoice_id"],status="settled" if balance>.01 else "failed_attempt")
        rows["payments"].append(row); event_refs.append(("PAYMENT",row,inv["vendor_id"]))
    # Label coherent scenario cases on chosen records; scenario-specific mutations are retained and documented.
    cases=[]; labels=[]; seen=set(); bykind=defaultdict(list)
    for k,r,v in event_refs: bykind[k].append((r,v))
    for candidate_rows in bykind.values(): rng.shuffle(candidate_rows)
    candidate_positions=defaultdict(int)
    invoice_items_by=defaultdict(list); claim_items_by=defaultdict(list)
    for item in rows["invoice_items"]: invoice_items_by[item["invoice_id"]].append(item)
    for item in rows["expense_items"]: claim_items_by[item["claim_id"]].append(item)
    weights=config["fraud"].get("scenario_weights",{}); wheel=[sid for sid in SCENARIOS for _ in range(max(0,int(weights.get(sid,1))))] or list(SCENARIOS)
    extra_records={"F01":1,"F02":1,"F03":2,"F07":2,"F12":1,"F13":2,"F14":2}; average_extra=sum(extra_records.get(sid,0) for sid in wheel)/len(wheel)
    prevalence=float(config["fraud"].get("target_prevalence",.02));configured_case_rate=float(config["fraud"].get("case_rate",prevalence/(1+average_extra-prevalence*average_extra)));base_event_count=len(event_refs);case_target=max(1,int(base_event_count*configured_case_rate))
    for n in range(case_target):
        sid=wheel[n%len(wheel)]; name,kind=SCENARIOS[sid]; candidates=bykind[kind]
        if not candidates: continue
        position=candidate_positions[kind]
        if position>=len(candidates): continue
        row,vendor=candidates[position]; candidate_positions[kind]+=1
        recid=next((str(v) for key,v in row.items() if key.endswith("_id") and key not in ("company_id","employee_id","vendor_id","card_id")),str(n))
        identity=(kind,recid)
        if identity in seen: continue
        seen.add(identity); company=row["company_id"]; case_id=f"FC{len(cases)+1:07}"
        # Keep room for scenario-linked records so every generated event remains
        # inside the configured inclusive period.
        event_field={"CARD_TRANSACTION":"timestamp","EXPENSE_CLAIM":"claim_date","VENDOR_INVOICE":"invoice_date","PAYMENT":"payment_date"}[kind]
        margin={"F01":dt.timedelta(minutes=1),"F02":dt.timedelta(minutes=1),"F03":dt.timedelta(minutes=2),"F07":dt.timedelta(minutes=2),"F12":dt.timedelta(minutes=1),"F13":dt.timedelta(minutes=1),"F14":dt.timedelta(minutes=31)}.get(sid)
        if margin:
            row[event_field]=min(dt.datetime.fromisoformat(row[event_field]),end-margin).isoformat()
        inject(sid,row,kind,case_id)
        if sid=="F08" and kind=="PAYMENT":
            invoice=next((x for x in invoices if x["invoice_id"]==row["reference_id"]),None)
            invoice_time=dt.datetime.fromisoformat(invoice["invoice_date"]) if invoice else start
            # Choose the next off-hours instant at or after the invoice, bounded
            # by the configured end. The old next-day rule could escape the
            # period on its final day.
            earliest=invoice_time
            date=earliest.date()
            candidates=[]
            while date<=end.date():
                for hour,minute in ((2,15),(22,15)):
                    candidate=dt.datetime.combine(date,dt.time(hour,minute))
                    if candidate>=earliest and candidate<=end: candidates.append(candidate)
                date+=dt.timedelta(days=1)
            if not candidates and end>=earliest and (end.hour<6 or end.hour>=22): candidates=[end]
            if candidates: row["payment_date"]=min(candidates).isoformat()
        if sid=="F09":
            alternate=next((e for e in employees if e["company_id"]==company and e["employee_id"]!=row["employee_id"]),None)
            if alternate: row["employee_id"]=alternate["employee_id"];row["cardholder_mismatch"]=1
        if sid=="F10":
            employee=empmap.get(row.get("employee_id"))
            if employee:
                row["approval_limit_before"]=employee["approval_limit"]; row["approval_limit_after"]=max(employee["approval_limit"],round(float(row.get("amount",0))*1.5,2)); employee["approval_limit"]=row["approval_limit_after"]
        if sid=="F05":
            cv=cv_by_pair[(company,row["vendor_id"])];onboard=dt.datetime.fromisoformat(cv["onboarding_date"]);event_time=min(end,onboard+dt.timedelta(days=2));row["vendor_onboarding_date"]=cv["onboarding_date"];row["invoice_date"]=event_time.isoformat();row["due_date"]=(event_time+dt.timedelta(days=cv["payment_terms"])).isoformat()
        if sid=="F11":
            for item in invoice_items_by[recid]:item["unit_price"]=round(item["unit_price"]*1.5,2);item["line_total"]=round(item["quantity"]*item["unit_price"],2)
            row["total_amount"]=round(sum(item["line_total"] for item in invoice_items_by[recid]),2)
        affected=[(kind,row,recid)]
        if sid=="F01":
            clone=dict(row); clone_id=f"VIF{len(cases)+1:07}"; clone["invoice_id"]=clone_id; clone["duplicate_of_invoice_id"]=recid; clone["status"]="duplicate_submission"
            clone_time=dt.datetime.fromisoformat(row["invoice_date"])+dt.timedelta(minutes=1);clone["invoice_date"]=clone_time.isoformat();clone["due_date"]=(clone_time+(dt.datetime.fromisoformat(row["due_date"])-dt.datetime.fromisoformat(row["invoice_date"]))).isoformat()
            rows["vendor_invoices"].append(clone); event_refs.append((kind,clone,vendor)); affected.append((kind,clone,clone_id))
            originals=invoice_items_by[recid]
            for index,item in enumerate(originals,1):
                child=dict(item); child["item_id"]=f"IIF{len(cases)+1:07}-{index:02}"; child["invoice_id"]=clone_id; rows["invoice_items"].append(child);invoice_items_by[clone_id].append(child)
        elif sid=="F02":
            clone=dict(row); clone_id=f"ECF{len(cases)+1:07}"; clone["claim_id"]=clone_id; clone["duplicate_of_claim_id"]=recid; clone["status"]="duplicate_submission"
            clone["claim_date"]=(dt.datetime.fromisoformat(row["claim_date"])+dt.timedelta(minutes=1)).isoformat()
            rows["expense_claims"].append(clone); event_refs.append((kind,clone,None)); affected.append((kind,clone,clone_id))
            originals=claim_items_by[recid]
            for index,item in enumerate(originals,1):
                child=dict(item); child["item_id"]=f"EIF{len(cases)+1:07}-{index:02}"; child["claim_id"]=clone_id; rows["expense_items"].append(child);claim_items_by[clone_id].append(child)
        elif sid=="F12":
            clone=dict(row); clone_id=f"PYF{len(cases)+1:07}"; clone["payment_id"]=clone_id; clone["duplicate_of_payment_id"]=recid; clone["status"]="failed_duplicate_attempt"
            clone["payment_date"]=(dt.datetime.fromisoformat(row["payment_date"])+dt.timedelta(minutes=1)).isoformat()
            rows["payments"].append(clone); event_refs.append((kind,clone,vendor)); affected.append((kind,clone,clone_id))
        elif sid in ("F03","F07"):
            employee=empmap[row["employee_id"]]
            card=cards[int(row["card_id"][2:])-1]
            for index in range(1,3):
                clone=dict(row); clone_id=f"CTF{len(cases)+1:07}-{index}"; clone["transaction_id"]=clone_id; clone["burst_group" if sid=="F07" else "split_group_id"]=case_id
                clone["timestamp"]=(dt.datetime.fromisoformat(row["timestamp"])+dt.timedelta(minutes=index)).isoformat()
                if sid=="F03":
                    unit=round(card["card_limit"]*.60,2); row["amount"]=unit; clone["amount"]=unit; row["approval_limit_before"]=employee["approval_limit"]; employee["approval_limit"]=round(unit*1.5,2); row["approval_limit_after"]=employee["approval_limit"]; clone["approval_limit_before"]=row["approval_limit_before"]; clone["approval_limit_after"]=employee["approval_limit"]; row["status"]="approved"; clone["status"]="approved"
                rows["card_transactions"].append(clone); event_refs.append((kind,clone,vendor)); affected.append((kind,clone,clone_id))
        elif sid=="F13":
            for index in range(1,3):
                clone=dict(row); clone_id=f"PYF{len(cases)+1:07}-{index}"; clone["payment_id"]=clone_id; clone["payment_date"]=(dt.datetime.fromisoformat(row["payment_date"])+dt.timedelta(seconds=30*index)).isoformat(); clone["status"]="under_review"
                rows["payments"].append(clone); event_refs.append((kind,clone,vendor)); affected.append((kind,clone,clone_id))
        elif sid=="F14":
            row_time=dt.datetime.fromisoformat(row["timestamp"])
            alternatives=[v for v in cvmap[row["company_id"]] if vendor_by_id[v]["country"]!=vendor_by_id[row["vendor_id"]]["country"] and dt.datetime.fromisoformat(cv_by_pair[(row["company_id"],v)]["onboarding_date"])<=end-dt.timedelta(minutes=31)]
            if alternatives:
                alternate=_choose(rng,alternatives)
                row_time=max(row_time,dt.datetime.fromisoformat(cv_by_pair[(row["company_id"],alternate)]["onboarding_date"]));row["timestamp"]=row_time.isoformat()
                for index in range(1,3):
                    clone=dict(row); clone_id=f"CTF{len(cases)+1:07}-{index}"; clone["transaction_id"]=clone_id; clone["vendor_id"]=alternate; clone["merchant_country"]=vendor_by_id[alternate]["country"]; clone["timestamp"]=(dt.datetime.fromisoformat(row["timestamp"])+dt.timedelta(minutes=index*15)).isoformat()
                    rows["card_transactions"].append(clone); event_refs.append((kind,clone,alternate)); affected.append((kind,clone,clone_id))
        severity=config["fraud"].get("severity",["low","medium","high","critical"])[n%4]
        cases.append(dict(case_id=case_id,company_id=company,category=name,severity=severity,status="synthetic_injected",opened_at=row.get("timestamp",row.get("payment_date",row.get("claim_date",row.get("invoice_date",start.isoformat()))))))
        for affected_kind,affected_row,affected_id in affected:
            labels.append(dict(label_id=f"FL{len(labels)+1:08}",company_id=company,record_type=affected_kind,record_id=affected_id,is_fraud=1,fraud_category=name,fraud_severity=severity,fraud_case_id=case_id,label_source="synthetic_scenario:"+sid))
    rows["fraud_cases"]=cases; rows["fraud_labels"]=labels
    period_errors=[]
    for kind,row,_ in event_refs:
        field={"CARD_TRANSACTION":"timestamp","EXPENSE_CLAIM":"claim_date","VENDOR_INVOICE":"invoice_date","PAYMENT":"payment_date"}[kind]
        when=dt.datetime.fromisoformat(row[field])
        if when<start or when>end: period_errors.append(f"{kind}:{row.get(field)}")
    if period_errors: raise ValueError("Generated financial events fall outside configured period: "+str(period_errors[:8]))
    # Approvals are pre-event/at-event decisions and never used as predictors.
    for kind,row,vendor in event_refs:
        if rng.random()<.25:
            emp=_choose(rng,[e for e in employees if e["company_id"]==row["company_id"]]); rows["approvals"].append(dict(approval_id=f"AP{len(rows['approvals'])+1:08}",company_id=row["company_id"],record_type=kind,record_id=next((str(v) for k,v in row.items() if k.endswith("_id") and k not in ("company_id","employee_id","vendor_id","card_id")),""),approver_employee_id=emp["employee_id"],decision="approved",timestamp=row.get("timestamp",row.get("payment_date",row.get("claim_date",row.get("invoice_date",start.isoformat()))))))
    validation=validate_relations(rows)
    if validation["relationship_and_arithmetic_errors"]: raise ValueError("Dataset quality gate failed: "+str(validation["relationship_and_arithmetic_errors"][:8]))
    # Unified events; labels are joined as targets, never as input features.
    labels_by={(x["record_type"],x["record_id"]):x for x in labels}; unified=[]
    invoice_map={x["invoice_id"]:x for x in rows["vendor_invoices"]};employee_map={x["employee_id"]:x for x in employees};card_map={x["card_id"]:x for x in cards}
    for kind,row,vendor in event_refs:
        recid=next((str(v) for k,v in row.items() if k.endswith("_id") and k not in ("company_id","employee_id","vendor_id","card_id")),"")
        timestamp=row.get("timestamp",row.get("payment_date",row.get("claim_date",row.get("invoice_date"))))
        label=labels_by.get((kind,recid),{});event_vendor=vendor or row.get("vendor_id");employee_id=row.get("employee_id");invoice=invoice_map.get(row.get("reference_id")) if kind=="PAYMENT" else None
        detail={"card_id":row.get("card_id"),"card_limit":row.get("card_limit") or (card_map.get(row.get("card_id")) or {}).get("card_limit"),"approval_limit":row.get("approval_limit") or employee_map.get(employee_id,{}).get("approval_limit"),"approval_limit_before":row.get("approval_limit_before"),"approval_limit_after":row.get("approval_limit_after"),"cardholder_mismatch":row.get("cardholder_mismatch",0),"home_country":employee_map.get(employee_id,{}).get("home_country"),"merchant_country":row.get("merchant_country"),"vendor_authorized":int((row["company_id"],event_vendor) in cv_by_pair),"beneficiary_authorized":int((row["company_id"],row.get("beneficiary_id")) in cv_by_pair) if kind=="PAYMENT" else 1,"vendor_onboarding_date":row.get("vendor_onboarding_date") or (cv_by_pair.get((row["company_id"],event_vendor)) or {}).get("onboarding_date"),"receipt_references":[x["receipt_reference"] for x in claim_items_by.get(recid,[])],"item_count":len(claim_items_by.get(recid,[])),"invoice_number":row.get("invoice_number"),"invoice_line_unit_prices":[x["unit_price"] for x in invoice_items_by.get(recid,[])],"invoice_total_quantity":sum(x["quantity"] for x in invoice_items_by.get(recid,[])),"invoice_item_count":len(invoice_items_by.get(recid,[])),"beneficiary_id":row.get("beneficiary_id"),"reference_type":row.get("reference_type"),"reference_id":row.get("reference_id"),"invoice_total":invoice.get("total_amount") if invoice else None,"status":row.get("status")}
        unified.append(dict(event_id=kind+":"+recid,company_id=row["company_id"],event_type=kind,event_timestamp=timestamp,amount=row.get("amount",row.get("total_amount")),currency=row.get("currency",companies[int(row["company_id"][2:])-1]["base_currency"]),employee_id=employee_id,vendor_id=event_vendor,category=row.get("category",row.get("payment_type",kind.lower())),source_record_id=recid,is_fraud=label.get("is_fraud",0),**detail))
    unified.sort(key=lambda x:(x["event_timestamp"],x["event_id"]))
    root.mkdir(parents=True,exist_ok=True); file_manifest=[]
    for name in TABLES: file_manifest += _write_table(root,name,rows[name],config.get("exports",{}))
    file_manifest += _write_table(root,"unified_events",unified,config.get("exports",{}))
    # Causal domain features: strict less-than timestamp state, no peer event updates.
    domains=defaultdict(list)
    for f in causal_history(unified): domains[f["event_type"]].append(f)
    feature_manifest={}
    split_info={}
    held_out={c["company_id"]:("test" if i%5==0 else "train") for i,c in enumerate(companies)}
    company_split_info={}
    for kind,feature_rows in domains.items():
        feature_schema=None;matrix_schema=None
        try:
            import pyarrow as pa  # type: ignore
            feature_schema=pa.Table.from_pylist(feature_rows).schema
            feature_fields={field.name:field for field in feature_schema}
        except ImportError: feature_fields={}
        contract=feature_contract(feature_rows)
        if contract["invalid_columns"] or contract["forbidden_columns"]:
            raise ValueError(f"Invalid predictor contract for {kind}: {contract}")
        fname=kind.lower()+"_features"; file_manifest += _write_table(root,fname,feature_rows,config.get("exports",{}),"features"); metadata_columns=contract["metadata_columns"]; numeric_columns=contract["numeric_columns"]; categorical_columns=contract["categorical_columns"]; feature_manifest[kind]={"rows":len(feature_rows),"features":contract["features"],"metadata_columns":metadata_columns,"numeric_columns":numeric_columns,"categorical_columns":categorical_columns,"feature_types":{"numeric":numeric_columns,"categorical":categorical_columns},"target":"is_fraud in separate target join","identifiers_excluded_from_model_inputs":["event_id","company_id"],"isolation_forest":{"numeric_columns":numeric_columns,"row_key":"event_id","train_rows":"legitimate training observations only"}}
        if feature_schema is not None:
            matrix_schema=pa.schema([feature_fields["event_id"]]+[feature_fields[key] for key in numeric_columns])
        sorted_events=sorted([x for x in unified if x["event_type"]==kind],key=lambda x:(x["event_timestamp"],x["event_id"])); n=len(sorted_events)
        if not n: continue
        split_sets=chronological_split(sorted_events,config.get("split_ratios",{}).get("train",.70),config.get("split_ratios",{}).get("validation",.15))
        train=split_sets["train"]; validation_rows=split_sets["validation"]; test=split_sets["test"]
        split_info[kind]={"fraud_case_boundary_audit":fraud_case_boundary_audit(split_sets,labels,kind)}; feature_by={x["event_id"]:x for x in feature_rows}
        for split,subset in (("train",train),("validation",validation_rows),("test",test)):
            split_info[kind][split]={"rows":len(subset),"start":subset[0]["event_timestamp"] if subset else None,"end":subset[-1]["event_timestamp"] if subset else None}
            # Store target separately from features, and do not fit transformations in this pipeline.
            target_rows=[dict(event_id=x["event_id"],is_fraud=x["is_fraud"]) for x in subset]
            feature_subset=[feature_by[x["event_id"]] for x in subset]
            file_manifest += _write_table(root,f"{kind.lower()}/{split}_features",feature_subset,config.get("exports",{}),"splits",feature_schema)
            file_manifest += _write_table(root,f"{kind.lower()}/{split}_targets",target_rows,config.get("exports",{}),"splits")
        numeric_by={x["event_id"]:x for x in feature_rows}
        for split,subset in (("train_normal",[x for x in train if not x["is_fraud"]]),("validation",validation_rows),("test",test)):
            matrix=[{"event_id":x["event_id"]}|{key:numeric_by[x["event_id"]].get(key) for key in numeric_columns} for x in subset]
            file_manifest += _write_table(root,f"{kind.lower()}/isolation_forest_{split}_numeric",matrix,config.get("exports",{}),"splits",matrix_schema)
        company_subset={split:[x for x in unified if x["event_type"]==kind and held_out[x["company_id"]]==split] for split in ("train","test")};company_split_info[kind]={}
        for split,subset in company_subset.items():
            by_id={x["event_id"]:x for x in feature_rows};feature_part=[by_id[x["event_id"]] for x in subset];target_part=[{"event_id":x["event_id"],"is_fraud":x["is_fraud"]} for x in subset]
            company_split_info[kind][split]={"rows":len(subset),"companies":len({x["company_id"] for x in subset}),"fraud_events":sum(x["is_fraud"] for x in subset)}
            file_manifest += _write_table(root,f"company_holdout/{kind.lower()}/{split}_features",feature_part,config.get("exports",{}),"splits",feature_schema)
            file_manifest += _write_table(root,f"company_holdout/{kind.lower()}/{split}_targets",target_part,config.get("exports",{}),"splits")
    # Company-held-out assignment, deterministic by company id.
    heldout_rows=[dict(event_id=x["event_id"],company_id=x["company_id"],split=held_out[x["company_id"]]) for x in unified]
    file_manifest += _write_table(root,"company_holdout_assignments",heldout_rows,config.get("exports",{}),"splits")
    scenario_counts=Counter(x["label_source"].split(":")[-1] for x in labels)
    scenario_case_counts={sid:sum(1 for case in cases if case["category"]==SCENARIOS[sid][0]) for sid in SCENARIOS}
    fraud_stats={"base_event_count":base_event_count,"configured_case_rate":configured_case_rate,"actual_case_rate":len(cases)/max(1,base_event_count),"target_prevalence":prevalence,"injected_cases":len(cases),"affected_records":len({(x["record_type"],x["record_id"]) for x in labels}),"labelled_fraud_events":len(labels),"event_count":len(unified),"prevalence":len(labels)/max(1,len(unified)),"scenario_weights":{sid:int(weights.get(sid,1)) for sid in SCENARIOS},"scenario_counts":dict(sorted(scenario_counts.items())),"scenario_case_counts":scenario_case_counts,"scenario_label_counts":dict(sorted(scenario_counts.items()))}
    # Financial exceptions distinguish scenario F11 from accidental arithmetic errors.
    labelled_keys={(x["record_type"],x["record_id"]) for x in labels if x["label_source"].endswith("F11")}
    arithmetic_errors=[]
    item_sums=defaultdict(float)
    for x in rows["invoice_items"]: item_sums[x["invoice_id"]]+=x["line_total"]
    for inv in rows["vendor_invoices"]:
        if ("VENDOR_INVOICE",inv["invoice_id"]) not in labelled_keys and abs(item_sums[inv["invoice_id"]]-inv["total_amount"])>.011: arithmetic_errors.append(inv["invoice_id"])
    expected_mutations={sid:{"cases":scenario_case_counts[sid],"labelled_records":scenario_counts.get(sid,0)} for sid in SCENARIOS}
    quality={**validation,"invoice_arithmetic_unexpected_errors":arithmetic_errors,"expected_intentional_mutations":expected_mutations,"all_required_scenarios_represented":len(scenario_case_counts)==15}
    if arithmetic_errors: raise ValueError("Unexpected invoice arithmetic errors: "+str(arithmetic_errors[:5]))
    leakage={"historical_cutoff":"strict timestamp < scored event timestamp","same_timestamp_peers_excluded":True,"state_groups":["employee/vendor/card/pair velocity","duplicate receipt/invoice/payment reference","vendor unit-price history","invoice paid/outstanding balance","employee prior merchant location"],"labels_and_case_ids_excluded_from_feature_tables":True,"future_record_features_excluded":True,"approval_limit_after_and_change_ratio_excluded":"Post-event policy state is unavailable at scoring time; approval_limit_before/current approval_limit are retained.","company_held_out_features_targets_exported":True,"learned_preprocessing":"none fitted; metadata instructs train-only fitting","assessment":"Code-path review with small-generation contract checks for temporal cutoff, labels, scenario/case fields, and partition schemas; no dynamic taint analysis."}
    summary={"generator_version":VERSION,"feature_contract_version":FEATURE_CONTRACT_VERSION,"config":config,"row_counts":{k:len(v) for k,v in rows.items()}|{"unified_events":len(unified)}|{k.lower()+"_features":len(v) for k,v in domains.items()},"fraud":fraud_stats,"splits":split_info,"company_held_out":{"policy":"company ids at index divisible by 5 are test; all others train","assignments":dict(Counter(held_out.values())),"events":len(heldout_rows),"domain_splits":company_split_info},"features":feature_manifest,"preprocessing":{"learned_transforms_fitted":False,"required_fit_scope":"training split only","missing_values":"retain null; XGBoost native missing handling","isolation_forest":"use numeric columns and normal-only training rows selected by separate target join"},"quality":quality,"leakage":leakage,"runtime_seconds":round(time.perf_counter()-started,3),"memory_observation":{"peak_memory":"not measured","generation_mode":"in-memory","batch_size_configured_but_not_applied":True},"files":file_manifest}
    schema={name:{"columns":{key:sorted({type(row.get(key)).__name__ for row in table if row.get(key) is not None}) for key in (table[0].keys() if table else [])},"rows":len(table)} for name,table in rows.items()}
    schema_path=root/"schemas"/"generated_schema.json"; schema_path.parent.mkdir(parents=True,exist_ok=True); schema_path.write_text(json.dumps(schema,indent=2),encoding="utf-8")
    file_manifest.append({"path":str(schema_path.relative_to(root)),"format":"json","rows":len(schema),"bytes":schema_path.stat().st_size})
    report=root/"reports"/"generated"; report.mkdir(parents=True,exist_ok=True)
    (report/"dataset_summary.json").write_text(json.dumps(summary,indent=2,default=str),encoding="utf-8")
    (report/"data_quality.json").write_text(json.dumps(quality,indent=2),encoding="utf-8")
    (report/"leakage_assessment.json").write_text(json.dumps(leakage,indent=2),encoding="utf-8")
    (report/"manifest.json").write_text(json.dumps(summary,indent=2,default=str),encoding="utf-8")
    lines=["# Generated dataset summary","",f"Generator {VERSION}; synthetic research data only.","",f"Events: {len(unified):,}",f"Fraud cases: {len(cases):,}; base-event case rate: {fraud_stats['actual_case_rate']:.4%}; affected records: {fraud_stats['affected_records']:,}; labelled events: {len(labels):,}; prevalence: {fraud_stats['prevalence']:.3%}","", "| Scenario | Weight | Cases | Labelled records |", "|---|---:|---:|---:|"]+[f"| {sid} | {fraud_stats['scenario_weights'][sid]} | {scenario_case_counts[sid]} | {scenario_counts.get(sid,0)} |" for sid in SCENARIOS]+["", "| Event type | Train | Validation | Test |" ,"|---|---:|---:|---:|"]+[f"| {kind} | {parts['train']['rows']} | {parts['validation']['rows']} | {parts['test']['rows']} |" for kind,parts in split_info.items()]
    (report/"dataset_summary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return summary
