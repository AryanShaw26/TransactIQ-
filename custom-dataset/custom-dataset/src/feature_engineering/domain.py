from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict, deque
from typing import Any

COUNTRY_COORDS={"US":(39.8,-98.6),"CA":(56.1,-106.3),"GB":(55.4,-3.4),"DE":(51.2,10.4),"IN":(20.6,78.9)}
WINDOWS={"1h":3600,"24h":86400,"7d":7*86400,"30d":30*86400}

def _new_state()->dict[str,Any]:
    return {"count":0,"sum":0.0,"max":None,"recent":deque(),"recent_sum":0.0,"employees":set()}

def _distance_km(a:str|None,b:str|None)->float|None:
    if not a or not b or a not in COUNTRY_COORDS or b not in COUNTRY_COORDS:return None
    lat1,lon1=map(math.radians,COUNTRY_COORDS[a]);lat2,lon2=map(math.radians,COUNTRY_COORDS[b])
    dlat=lat2-lat1;dlon=lon2-lon1;h=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return round(6371*2*math.asin(min(1,math.sqrt(h))),2)

def build_domain_features(events:list[dict[str,Any]])->list[dict[str,Any]]:
    """Score timestamp peers from prior state, then update all state for that timestamp."""
    states:dict[tuple[str,str],dict[str,Any]]=defaultdict(_new_state)
    receipts=defaultdict(int);invoice_numbers=defaultdict(int);payment_refs=defaultdict(int);vendor_prices=defaultdict(lambda:[0.0,0])
    last_beneficiary:dict[str,str]={};last_geo:dict[str,tuple[dt.datetime,str]]={};invoice_paid=defaultdict(float)
    output=[];ordered=sorted(events,key=lambda x:(x["event_timestamp"],x["event_id"]));i=0
    while i<len(ordered):
        j=i+1
        while j<len(ordered) and ordered[j]["event_timestamp"]==ordered[i]["event_timestamp"]:j+=1
        group=ordered[i:j];pending=[]
        for e in group:
            stamp=dt.datetime.fromisoformat(e["event_timestamp"]);employee=e.get("employee_id") or "";vendor=e.get("vendor_id") or "";card=e.get("card_id") or "";amount=float(e.get("amount") or 0)
            keys={"employee":("employee",employee) if employee else None,"vendor":("vendor",e.get("company_id","")+":"+vendor) if vendor else None,"card":("card",card) if card else None,"pair":("pair",employee+":"+vendor) if employee and vendor else None}
            prior={}
            for label,key in keys.items():
                state=states[key] if key else _new_state()
                while state["recent"] and (stamp-state["recent"][0][0]).total_seconds()>WINDOWS["30d"]:
                    _,old_amount,_=state["recent"].popleft();state["recent_sum"]-=old_amount
                prior[label]=state
            def window(state:dict[str,Any],seconds:int)->tuple[int,float]:
                recent=[x for x in state["recent"] if (stamp-x[0]).total_seconds()<=seconds]
                return len(recent),round(sum(x[1] for x in recent),2)
            when=stamp
            f={"event_id":e["event_id"],"company_id":e["company_id"],"event_type":e["event_type"],"event_timestamp":e["event_timestamp"],"amount":amount,"currency":e["currency"],"category":e["category"],"hour":when.hour,"weekday":when.weekday(),"month":when.month,"is_weekend":int(when.weekday()>=5),"is_off_hours":int(when.hour<6 or when.hour>=22)}
            emp=prior["employee"];ven=prior["vendor"];pair=prior["pair"];card_state=prior["card"]
            for prefix,state in (("employee",emp),("vendor",ven),("employee_vendor",pair),("card",card_state)):
                f[prefix+"_prior_count"]=state["count"]
                f[prefix+"_prior_avg_amount"]=round(state["sum"]/state["count"],2) if state["count"] else None
                f[prefix+"_prior_max_amount"]=state["max"]
                for label,seconds in WINDOWS.items():
                    count,total=window(state,seconds);f[prefix+"_prior_"+label+"_count"]=count;f[prefix+"_prior_"+label+"_sum"]=total
            f["vendor_prior_distinct_employees"]=len(ven["employees"])
            f["prior_pair_count"]=pair["count"];f["prior_pair_avg_amount"]=round(pair["sum"]/pair["count"],2) if pair["count"] else None;f["prior_pair_max_amount"]=pair["max"]
            f["prior_30d_count"]=window(pair,WINDOWS["30d"])[0];f["prior_30d_sum"]=window(pair,WINDOWS["30d"])[1]
            f["amount_vs_employee_prior_avg"]=round(amount/(emp["sum"]/emp["count"]),4) if emp["count"] and emp["sum"]>0 else None
            f["amount_vs_vendor_prior_avg"]=round(amount/(ven["sum"]/ven["count"]),4) if ven["count"] and ven["sum"]>0 else None
            if e["event_type"]=="CARD_TRANSACTION":
                card_limit=e.get("card_limit");approval=e.get("approval_limit");country=e.get("merchant_country");home=e.get("home_country")
                prior_geo=last_geo.get(employee);distance=_distance_km(home,country)
                gap_hours=(when-prior_geo[0]).total_seconds()/3600 if prior_geo else None
                travel_distance=_distance_km(prior_geo[1],country) if prior_geo else None
                speed=round(travel_distance/gap_hours,2) if travel_distance is not None and gap_hours and gap_hours>0 else None
                # Only the policy value recorded before scoring is available. A
                # post-event approval change is an outcome and must not enter X.
                f.update({"card_limit":card_limit,"approval_limit":approval,"amount_to_card_limit":round(amount/card_limit,4) if card_limit else None,"amount_to_approval_limit":round(amount/approval,4) if approval else None,"approval_limit_before":e.get("approval_limit_before",approval),"cardholder_mismatch":int(bool(e.get("cardholder_mismatch",0))),"vendor_authorized":int(bool(e.get("vendor_authorized",1))),"employee_velocity_1h":window(emp,WINDOWS["1h"])[0],"employee_velocity_24h":window(emp,WINDOWS["24h"])[0],"employee_velocity_7d":window(emp,WINDOWS["7d"])[0],"card_velocity_1h":window(card_state,WINDOWS["1h"])[0],"card_velocity_24h":window(card_state,WINDOWS["24h"])[0],"card_velocity_7d":window(card_state,WINDOWS["7d"])[0],"vendor_velocity_24h":window(ven,WINDOWS["24h"])[0],"vendor_onboarding_age_days":max(0,(when-dt.datetime.fromisoformat(e["vendor_onboarding_date"])).total_seconds()/86400) if e.get("vendor_onboarding_date") else None,"merchant_country":country,"home_country":home,"home_to_merchant_distance_km":distance,"prior_location_distance_km":travel_distance,"hours_since_prior_employee_card_event":round(gap_hours,3) if gap_hours is not None else None,"implied_travel_speed_kmh":speed,"impossible_travel_speed_flag":int(speed is not None and speed>900)})
            elif e["event_type"]=="EXPENSE_CLAIM":
                refs=e.get("receipt_references") or [];duplicate_receipts=sum(receipts[(employee,ref)] for ref in refs)
                f.update({"expense_item_count":e.get("item_count",0),"duplicate_receipt_count":duplicate_receipts,"claimed_amount_per_item":round(amount/e["item_count"],2) if e.get("item_count") else None,"employee_claim_velocity_30d":window(emp,WINDOWS["30d"])[0]})
            elif e["event_type"]=="VENDOR_INVOICE":
                invoice_key=(e["company_id"],vendor,e.get("invoice_number",""));prices=e.get("invoice_line_unit_prices") or [];mean_price=sum(prices)/len(prices) if prices else None
                price_sum,price_count=vendor_prices[(e["company_id"],vendor)];vendor_mean=price_sum/price_count if price_count else None
                age=(when-dt.datetime.fromisoformat(e["vendor_onboarding_date"])).total_seconds()/86400 if e.get("vendor_onboarding_date") else None
                f.update({"duplicate_invoice_prior_count":invoice_numbers[invoice_key],"vendor_onboarding_age_days":max(0,age) if age is not None else None,"invoice_item_count":e.get("invoice_item_count",0),"invoice_total_quantity":e.get("invoice_total_quantity",0),"invoice_mean_unit_price":round(mean_price,2) if mean_price is not None else None,"vendor_prior_mean_unit_price":round(vendor_mean,2) if vendor_mean is not None else None,"invoice_unit_price_deviation_ratio":round(mean_price/vendor_mean,4) if mean_price is not None and vendor_mean and vendor_mean>0 else None,"invoice_amount_vs_vendor_prior_avg":round(amount/(ven["sum"]/ven["count"]),4) if ven["count"] and ven["sum"]>0 else None,"vendor_invoice_velocity_30d":window(ven,WINDOWS["30d"])[0]})
            else:
                beneficiary=e.get("beneficiary_id");ref=(e["company_id"],beneficiary,e.get("reference_type"),e.get("reference_id"),round(amount,2));invoice_total=e.get("invoice_total");paid_before=invoice_paid[(e["company_id"],e.get("reference_id"))]
                f.update({"payment_velocity_24h":window(emp,WINDOWS["24h"])[0],"payment_velocity_7d":window(emp,WINDOWS["7d"])[0],"duplicate_payment_reference_count":payment_refs[ref],"beneficiary_change":int(bool(employee and employee in last_beneficiary and last_beneficiary[employee]!=beneficiary)),"beneficiary_authorized":int(bool(e.get("beneficiary_authorized",1))),"payment_to_invoice_ratio":round(amount/invoice_total,4) if invoice_total else None,"invoice_outstanding_before":round(max(0,invoice_total-paid_before),2) if invoice_total is not None else None,"amount_to_outstanding_ratio":round(amount/(invoice_total-paid_before),4) if invoice_total is not None and invoice_total>paid_before else None,"beneficiary_prior_count":ven["count"],"beneficiary_prior_avg_amount":round(ven["sum"]/ven["count"],2) if ven["count"] else None})
            # Generic cross-domain state fields are all-null when a domain has
            # no corresponding entity (for example card history on invoices).
            # Keeping them creates unusable Arrow null-typed columns, so emit
            # only state groups that can exist for this transaction domain.
            drop_by_domain={
                "CARD_TRANSACTION": set(),
                "EXPENSE_CLAIM": {"vendor","employee_vendor","card"},
                "VENDOR_INVOICE": {"employee","employee_vendor","card"},
                "PAYMENT": {"card"},
            }[e["event_type"]]
            for prefix in drop_by_domain:
                for suffix in ("prior_count","prior_avg_amount","prior_max_amount"):
                    f.pop(prefix+"_"+suffix,None)
                for label in WINDOWS:
                    f.pop(prefix+"_prior_"+label+"_count",None)
                    f.pop(prefix+"_prior_"+label+"_sum",None)
            if "vendor" in drop_by_domain: f.pop("vendor_prior_distinct_employees",None)
            if "employee_vendor" in drop_by_domain:
                for key in ("prior_pair_count","prior_pair_avg_amount","prior_pair_max_amount","prior_30d_count","prior_30d_sum"): f.pop(key,None)
            if "employee" in drop_by_domain: f.pop("amount_vs_employee_prior_avg",None)
            if "vendor" in drop_by_domain: f.pop("amount_vs_vendor_prior_avg",None)
            output.append(f)
            pending.append((e,keys,amount,stamp))
        # Strict cutoff: no event in this timestamp group updates another peer.
        for e,keys,amount,stamp in pending:
            employee=e.get("employee_id") or "";vendor=e.get("vendor_id") or ""
            for label,key in keys.items():
                if not key:continue
                state=states[key];state["count"]+=1;state["sum"]+=amount;state["max"]=amount if state["max"] is None else max(state["max"],amount);state["recent"].append((stamp,amount,employee or None));state["recent_sum"]+=amount
                if label=="vendor" and employee:state["employees"].add(employee)
            if e["event_type"]=="EXPENSE_CLAIM":
                for ref in e.get("receipt_references") or []:receipts[(employee,ref)]+=1
            elif e["event_type"]=="VENDOR_INVOICE":
                invoice_numbers[(e["company_id"],vendor,e.get("invoice_number",""))]+=1
                prices=e.get("invoice_line_unit_prices") or [];key=(e["company_id"],vendor);vendor_prices[key][0]+=sum(prices);vendor_prices[key][1]+=len(prices)
            elif e["event_type"]=="PAYMENT":
                ref=(e["company_id"],e.get("beneficiary_id"),e.get("reference_type"),e.get("reference_id"),round(amount,2));payment_refs[ref]+=1
                if employee:last_beneficiary[employee]=e.get("beneficiary_id")
                if e.get("status")=="settled":invoice_paid[(e["company_id"],e.get("reference_id"))]+=amount
            if e["event_type"]=="CARD_TRANSACTION" and employee:last_geo[employee]=(stamp,e.get("merchant_country"))
        i=j
    return output
