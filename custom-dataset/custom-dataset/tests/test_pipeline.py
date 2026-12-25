from pathlib import Path
import csv
import sys
import unittest
import importlib.util
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.pipeline import SCENARIOS, _write_table, causal_history, chronological_split, feature_contract, fraud_case_boundary_audit, generate, load_config
from src.fraud_engine.scenarios import GENERATORS
from src.feature_engineering.domain import build_domain_features

ROOT=Path(__file__).resolve().parents[1]
class PipelineTests(unittest.TestCase):
    def test_feature_contract_rejects_mixed_and_leakage_columns(self):
        contract=feature_contract([{"event_id":"a","company_id":"co","event_type":"PAYMENT","event_timestamp":"2025-01-01T00:00:00","amount":1.0,"category":"x","fraud_case_id":"case"},{"event_id":"b","company_id":"co","event_type":"PAYMENT","event_timestamp":"2025-01-02T00:00:00","amount":"bad","category":"y","fraud_case_id":"case2"}])
        self.assertEqual(contract["numeric_columns"],[])
        self.assertEqual(contract["categorical_columns"],["category"])
        self.assertEqual(contract["invalid_columns"],{"amount":["float","str"]})
        self.assertEqual(contract["forbidden_columns"],["fraud_case_id"])

    def test_parquet_writer_preserves_columns_added_after_first_row(self):
        if not importlib.util.find_spec("pyarrow"):
            self.skipTest("pyarrow is required for Parquet integrity checks")
        import tempfile
        import pyarrow.parquet as pq
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rows=[{"id":"a","amount":1.0},{"id":"b","amount":2.0,"scenario_marker":"F01"}]
            _write_table(root,"late_columns",rows,{"csv":True,"parquet":True})
            parquet=pq.read_table(root/"data/raw/late_columns.parquet").to_pylist()
            with (root/"data/raw/late_columns.csv").open(encoding="utf-8",newline="") as stream:
                csv_rows=list(csv.DictReader(stream))
            self.assertEqual(parquet[1]["scenario_marker"],"F01")
            self.assertEqual(parquet[0]["scenario_marker"],None)
            self.assertEqual(csv_rows[1]["scenario_marker"],parquet[1]["scenario_marker"])

    def test_approval_policy_features_are_scoring_time_only(self):
        event={"event_id":"a","company_id":"co","event_type":"CARD_TRANSACTION","event_timestamp":"2025-01-01T10:00:00","amount":60,"currency":"USD","category":"travel","employee_id":"e","vendor_id":"v","card_id":"c","card_limit":100,"approval_limit":50,"approval_limit_before":50,"approval_limit_after":100,"approval_limit_change_ratio":2}
        feature=build_domain_features([event])[0]
        self.assertEqual(feature["approval_limit"],50)
        self.assertEqual(feature["approval_limit_before"],50)
        self.assertNotIn("approval_limit_after",feature)
        self.assertNotIn("approval_limit_change_ratio",feature)
        contract=feature_contract([feature])
        self.assertFalse(any("after" in x or "change_ratio" in x for x in contract["features"]))

    def test_all_scenario_definitions(self):
        self.assertEqual(len(SCENARIOS),15)
        self.assertEqual(set(SCENARIOS),{f"F{i:02}" for i in range(1,16)})
        self.assertEqual(set(GENERATORS),set(SCENARIOS))
        for sid,(_,kind) in SCENARIOS.items():
            row={"invoice_id":"i","claim_id":"c","payment_id":"p","transaction_id":"t","total_amount":100,"amount":20,"timestamp":"2025-01-01T12:00:00","payment_date":"2025-01-01T12:00:00","invoice_date":"2025-01-01T12:00:00","claim_date":"2025-01-01T12:00:00"}
            before=dict(row); GENERATORS[sid](row,kind,"case")
            self.assertNotEqual(row,before,sid)
    def test_dev_config_loads(self):
        config=load_config(ROOT/"config"/"dev.yaml")
        self.assertEqual(config["counts"]["card_transactions"],600)
        self.assertEqual(len(config["fraud"]["scenario_weights"]),15)
        self.assertGreater(len(set(config["fraud"]["scenario_weights"].values())),1)
    def test_generation_smoke(self):
        import tempfile
        config=load_config(ROOT/"config"/"dev.yaml")
        config["counts"]={"companies":2,"departments":4,"employees":12,"vendors":8,"corporate_cards":12,"card_transactions":60,"expense_claims":20,"expense_items":40,"vendor_invoices":20,"invoice_items":40,"payments":20}
        config["fraud"]["case_rate"]=0.5
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder); result=generate(config,target)
            self.assertEqual(result["row_counts"]["companies"],2)
            self.assertGreaterEqual(result["row_counts"]["unified_events"],120)
            self.assertGreater(result["fraud"]["injected_cases"],0)
            self.assertGreater(result["fraud"]["affected_records"],result["fraud"]["injected_cases"])
            self.assertTrue((target/"reports/generated/manifest.json").exists())
            self.assertTrue(result["leakage"]["same_timestamp_peers_excluded"])
            self.assertEqual(set(result["fraud"]["scenario_counts"]),set(SCENARIOS))
            self.assertEqual(set(result["fraud"]["scenario_case_counts"]),set(SCENARIOS))
            self.assertGreater(result["fraud"]["scenario_case_counts"]["F07"],result["fraud"]["scenario_case_counts"]["F04"])
            self.assertAlmostEqual(result["fraud"]["actual_case_rate"],result["fraud"]["injected_cases"]/result["fraud"]["base_event_count"])
            self.assertFalse(result["quality"]["relationship_and_arithmetic_errors"])
            self.assertTrue((target/"data/splits/company_holdout/card_transaction/train_features.csv").exists())
            self.assertTrue((target/"data/splits/company_holdout/card_transaction/train_targets.csv").exists())
            self.assertTrue((target/"data/splits/company_holdout/payment/test_features.csv").exists())
            if importlib.util.find_spec("pyarrow"):
                self.assertTrue((target/"data/splits/company_holdout/card_transaction/train_features.parquet").exists())
            if importlib.util.find_spec("pyarrow"):
                import pyarrow as pa
                import pyarrow.parquet as pq
                from audit_parquet_integrity import audit_file_pair
                self.assertEqual(pq.read_table(target/"data/raw/unified_events.parquet").num_rows,result["row_counts"]["unified_events"])
                for entry in result["files"]:
                    if entry.get("format")=="parquet":
                        integrity=audit_file_pair(target/entry["path"],entry["rows"])
                        self.assertTrue(integrity["row_count_ok"],entry["path"])
                        self.assertTrue(integrity["content_equal"],entry["path"])
                self.assertTrue((target/"data/splits/card_transaction/train_features.parquet").exists())
                matrix=pq.read_table(target/"data/splits/card_transaction/isolation_forest_train_normal_numeric.parquet")
                self.assertNotIn("is_fraud",matrix.schema.names)
                assignments=pq.read_table(target/"data/splits/company_holdout_assignments.parquet").to_pylist()
                by_company={}
                for row in assignments: by_company.setdefault(row["company_id"],set()).add(row["split"])
                self.assertTrue(all(len(splits)==1 for splits in by_company.values()))
                manifest=result
                self.assertFalse(manifest["preprocessing"]["learned_transforms_fitted"])
                card_schema=pq.read_table(target/"data/features/card_transaction_features.parquet").schema.names
                expense_schema=pq.read_table(target/"data/features/expense_claim_features.parquet").schema.names
                invoice_schema=pq.read_table(target/"data/features/vendor_invoice_features.parquet").schema.names
                payment_schema=pq.read_table(target/"data/features/payment_features.parquet").schema.names
                self.assertIn("cardholder_mismatch",card_schema);self.assertIn("amount_to_card_limit",card_schema);self.assertIn("implied_travel_speed_kmh",card_schema)
                self.assertIn("duplicate_receipt_count",expense_schema)
                self.assertIn("invoice_unit_price_deviation_ratio",invoice_schema);self.assertIn("vendor_onboarding_age_days",invoice_schema)
                self.assertIn("beneficiary_change",payment_schema);self.assertIn("invoice_outstanding_before",payment_schema)
                labels=pq.read_table(target/"data/raw/fraud_labels.parquet").to_pylist()
                feature_tables={"CARD_TRANSACTION":pq.read_table(target/"data/features/card_transaction_features.parquet").to_pylist(),"EXPENSE_CLAIM":pq.read_table(target/"data/features/expense_claim_features.parquet").to_pylist(),"VENDOR_INVOICE":pq.read_table(target/"data/features/vendor_invoice_features.parquet").to_pylist(),"PAYMENT":pq.read_table(target/"data/features/payment_features.parquet").to_pylist()}
                def scenario_rows(sid):
                    keys={(x["record_type"],x["record_id"]) for x in labels if x["label_source"].endswith(sid)}
                    return [feature for kind,table in feature_tables.items() for feature in table if (kind,feature["event_id"].split(":",1)[1]) in keys]
                self.assertTrue(any(x["duplicate_invoice_prior_count"]>0 for x in scenario_rows("F01")))
                self.assertTrue(any(x["duplicate_receipt_count"]>0 for x in scenario_rows("F02")))
                self.assertTrue(any(x["card_velocity_1h"]>0 for x in scenario_rows("F03")))
                self.assertTrue(any(x["beneficiary_authorized"]==0 for x in scenario_rows("F04")))
                self.assertTrue(any(x["vendor_onboarding_age_days"]<=2.1 for x in scenario_rows("F05")))
                self.assertTrue(any(x["amount"]>0 and x["amount_vs_employee_prior_avg"] is not None for x in scenario_rows("F06")))
                self.assertTrue(any(x["card_velocity_1h"]>0 for x in scenario_rows("F07")))
                self.assertTrue(any(x["is_off_hours"]==1 for x in scenario_rows("F08")))
                self.assertTrue(any(x["cardholder_mismatch"]==1 for x in scenario_rows("F09")))
                self.assertTrue(any(x["approval_limit_before"] is not None for x in scenario_rows("F10")))
                self.assertTrue(any(x["invoice_mean_unit_price"] is not None for x in scenario_rows("F11")))
                self.assertTrue(any(x["duplicate_payment_reference_count"]>0 for x in scenario_rows("F12")))
                self.assertTrue(any(x["payment_velocity_24h"]>0 for x in scenario_rows("F13")))
                self.assertTrue(any(x["impossible_travel_speed_flag"]==1 for x in scenario_rows("F14")))
                self.assertTrue(any(x["payment_to_invoice_ratio"]>1 for x in scenario_rows("F15")))
                forbidden={"is_fraud","fraud_case_id","fraud_category","fraud_severity","label_id","scenario_code","label_source","approval_limit_after","approval_limit_change_ratio"}
                for kind in ("expense_claim","vendor_invoice","card_transaction","payment"):
                    table=pq.read_table(target/f"data/features/{kind}_features.parquet"); names=set(table.schema.names)
                    self.assertFalse(names&forbidden,(kind,names&forbidden))
                    self.assertNotIn("null",{str(field.type) for field in table.schema},kind)
                    feature_spec=manifest["features"][kind.upper()]
                    self.assertEqual(set(feature_spec["numeric_columns"])|set(feature_spec["categorical_columns"]),set(feature_spec["features"]))
                    schemas=[pq.ParquetFile(target/f"data/splits/{kind}/{split}_features.parquet").schema_arrow for split in ("train","validation","test")]
                    schema_values=[[(f.name,str(f.type)) for f in schema] for schema in schemas]
                    self.assertEqual(schema_values[0],schema_values[1]);self.assertEqual(schema_values[0],schema_values[2])
                    hold=[pq.ParquetFile(target/f"data/splits/company_holdout/{kind}/{split}_features.parquet").schema_arrow for split in ("train","test")]
                    self.assertEqual([(f.name,str(f.type)) for f in hold[0]],[(f.name,str(f.type)) for f in hold[1]])
                    matrices=[pq.read_table(target/f"data/splits/{kind}/isolation_forest_{suffix}_numeric.parquet") for suffix in ("train_normal","validation","test")]
                    expected=["event_id"]+feature_spec["numeric_columns"]
                    self.assertEqual(matrices[0].schema.names,expected);self.assertEqual(matrices[1].schema.names,expected);self.assertEqual(matrices[2].schema.names,expected)
                    self.assertTrue(all(pa.types.is_integer(f.type) or pa.types.is_floating(f.type) for f in matrices[0].schema if f.name!="event_id"))
                    train_target={x["event_id"]:x["is_fraud"] for x in pq.read_table(target/f"data/splits/{kind}/train_targets.parquet").to_pylist()}
                    self.assertTrue(all(train_target[x["event_id"]]==0 for x in matrices[0].to_pylist()))
                    train_companies={x["company_id"] for x in pq.read_table(target/f"data/splits/company_holdout/{kind}/train_features.parquet",columns=["company_id"]).to_pylist()}
                    test_companies={x["company_id"] for x in pq.read_table(target/f"data/splits/company_holdout/{kind}/test_features.parquet",columns=["company_id"]).to_pylist()}
                    self.assertFalse(train_companies&test_companies)
                    for split in ("train","validation","test"):
                        for suffix in ("features","targets"):
                            parquet_path=target/f"data/splits/{kind}/{split}_{suffix}.parquet"
                            csv_path=target/f"data/splits/{kind}/{split}_{suffix}.csv"
                            with csv_path.open(encoding="utf-8",newline="") as stream:
                                reader=csv.reader(stream);header=next(reader);csv_rows=sum(1 for _ in reader)
                            self.assertEqual(header,pq.ParquetFile(parquet_path).schema_arrow.names)
                            self.assertEqual(csv_rows,pq.ParquetFile(parquet_path).metadata.num_rows)
                    for split in ("train","test"):
                        fids={x["event_id"] for x in pq.read_table(target/f"data/splits/company_holdout/{kind}/{split}_features.parquet",columns=["event_id"]).to_pylist()}
                        tids={x["event_id"] for x in pq.read_table(target/f"data/splits/company_holdout/{kind}/{split}_targets.parquet",columns=["event_id"]).to_pylist()}
                        self.assertEqual(fids,tids)
                payment_dates=[x["payment_date"] for x in pq.read_table(target/"data/raw/payments.parquet",columns=["payment_date"]).to_pylist()]
                self.assertLessEqual(max(payment_dates),config["period_end"])
    def test_seed_reproducibility(self):
        import tempfile
        config=load_config(ROOT/"config"/"dev.yaml")
        config["counts"]={"companies":2,"departments":4,"employees":12,"vendors":8,"corporate_cards":12,"card_transactions":30,"expense_claims":10,"expense_items":20,"vendor_invoices":10,"invoice_items":20,"payments":10}
        config["exports"]={"csv":True,"parquet":False}
        with tempfile.TemporaryDirectory() as first,tempfile.TemporaryDirectory() as second:
            generate(config,Path(first)); generate(config,Path(second))
            self.assertEqual((Path(first)/"data/raw/card_transactions.csv").read_bytes(),(Path(second)/"data/raw/card_transactions.csv").read_bytes())
    def test_temporal_features_exclude_peers_and_future(self):
        events=[{"event_id":"a","company_id":"c","event_type":"PAYMENT","event_timestamp":"2025-01-01T10:00:00","amount":10,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v"},{"event_id":"b","company_id":"c","event_type":"PAYMENT","event_timestamp":"2025-01-01T10:00:00","amount":99,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v"},{"event_id":"c","company_id":"c","event_type":"PAYMENT","event_timestamp":"2025-01-02T10:00:00","amount":20,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v"}]
        features={x["event_id"]:x for x in causal_history(events)}
        self.assertEqual(features["a"]["prior_pair_count"],0)
        self.assertEqual(features["b"]["prior_pair_count"],0)
        self.assertEqual(features["a"]["employee_prior_count"],0)
        self.assertEqual(features["b"]["vendor_prior_count"],0)
        self.assertEqual(features["c"]["prior_pair_count"],2)
        self.assertEqual(features["c"]["prior_pair_avg_amount"],54.5)
    def test_card_vendor_relationship_history_excludes_same_timestamp_peers(self):
        events=[
            {"event_id":"a","company_id":"co","event_type":"CARD_TRANSACTION","event_timestamp":"2025-01-01T10:00:00","amount":10,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v","card_id":"c","card_limit":100,"approval_limit":50,"merchant_country":"US","home_country":"US"},
            {"event_id":"b","company_id":"co","event_type":"CARD_TRANSACTION","event_timestamp":"2025-01-01T10:00:00","amount":20,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v","card_id":"c","card_limit":100,"approval_limit":50,"merchant_country":"GB","home_country":"US"},
            {"event_id":"c","company_id":"co","event_type":"CARD_TRANSACTION","event_timestamp":"2025-01-01T10:00:01","amount":30,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v","card_id":"c","card_limit":100,"approval_limit":50,"merchant_country":"DE","home_country":"US"},
        ]
        rows={x["event_id"]:x for x in build_domain_features(events)}
        for key in ("a","b"):
            self.assertEqual(rows[key]["employee_prior_count"],0);self.assertEqual(rows[key]["vendor_prior_count"],0);self.assertEqual(rows[key]["card_prior_count"],0);self.assertEqual(rows[key]["employee_vendor_prior_count"],0)
            self.assertIsNone(rows[key]["prior_location_distance_km"])
        self.assertEqual(rows["c"]["employee_prior_count"],2);self.assertEqual(rows["c"]["vendor_prior_count"],2);self.assertEqual(rows["c"]["card_prior_count"],2);self.assertEqual(rows["c"]["employee_vendor_prior_count"],2)
        self.assertIsNotNone(rows["c"]["prior_location_distance_km"])
    def test_fraud_case_boundary_audit_detects_crossing_without_reassigning(self):
        splits={"train":[{"event_id":"PAYMENT:p1"}],"validation":[{"event_id":"PAYMENT:p2"}],"test":[]}
        labels=[{"record_type":"PAYMENT","record_id":"p1","fraud_case_id":"case-a"},{"record_type":"PAYMENT","record_id":"p2","fraud_case_id":"case-a"}]
        audit=fraud_case_boundary_audit(splits,labels,"PAYMENT")
        self.assertEqual(audit["crossing_case_count"],1)
        self.assertEqual(audit["crossings_by_boundary"]["train/validation"],1)
        self.assertEqual([x["event_id"] for x in splits["train"]],["PAYMENT:p1"])
    def test_duplicate_features_are_strictly_prior(self):
        events=[]
        for event_id,kind in (("r1","EXPENSE_CLAIM"),("r2","EXPENSE_CLAIM"),("i1","VENDOR_INVOICE"),("i2","VENDOR_INVOICE"),("p1","PAYMENT"),("p2","PAYMENT")):
            row={"event_id":event_id,"company_id":"co","event_type":kind,"event_timestamp":"2025-01-01T10:00:00","amount":10,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v"}
            if kind=="EXPENSE_CLAIM": row.update(receipt_references=["receipt"],item_count=1)
            elif kind=="VENDOR_INVOICE": row.update(invoice_number="invoice",invoice_line_unit_prices=[10],invoice_item_count=1,invoice_total_quantity=1)
            else: row.update(beneficiary_id="v",reference_type="invoice",reference_id="ref",status="settled")
            events.append(row)
        events += [
            {"event_id":"r3","company_id":"co","event_type":"EXPENSE_CLAIM","event_timestamp":"2025-01-01T10:00:01","amount":10,"currency":"USD","category":"x","employee_id":"e","receipt_references":["receipt"],"item_count":1},
            {"event_id":"i3","company_id":"co","event_type":"VENDOR_INVOICE","event_timestamp":"2025-01-01T10:00:01","amount":10,"currency":"USD","category":"x","vendor_id":"v","invoice_number":"invoice","invoice_line_unit_prices":[10],"invoice_item_count":1,"invoice_total_quantity":1},
            {"event_id":"p3","company_id":"co","event_type":"PAYMENT","event_timestamp":"2025-01-01T10:00:01","amount":10,"currency":"USD","category":"x","employee_id":"e","vendor_id":"v","beneficiary_id":"v","reference_type":"invoice","reference_id":"ref","status":"settled"},
        ]
        rows={x["event_id"]:x for x in build_domain_features(events)}
        self.assertEqual(rows["r1"]["duplicate_receipt_count"],0);self.assertEqual(rows["r2"]["duplicate_receipt_count"],0);self.assertEqual(rows["r3"]["duplicate_receipt_count"],2)
        self.assertEqual(rows["i1"]["duplicate_invoice_prior_count"],0);self.assertEqual(rows["i2"]["duplicate_invoice_prior_count"],0);self.assertEqual(rows["i3"]["duplicate_invoice_prior_count"],2)
        self.assertEqual(rows["p1"]["duplicate_payment_reference_count"],0);self.assertEqual(rows["p2"]["duplicate_payment_reference_count"],0);self.assertEqual(rows["p3"]["duplicate_payment_reference_count"],2)
    def test_domain_feature_correctness(self):
        events=[
            {"event_id":"ct1","company_id":"co","event_type":"CARD_TRANSACTION","event_timestamp":"2025-01-01T10:00:00","amount":60,"currency":"USD","category":"travel","employee_id":"e","vendor_id":"v","card_id":"card","card_limit":100,"approval_limit":50,"cardholder_mismatch":1,"home_country":"US","merchant_country":"GB","vendor_onboarding_date":"2025-01-01T00:00:00"},
            {"event_id":"cl1","company_id":"co","event_type":"EXPENSE_CLAIM","event_timestamp":"2025-01-01T10:00:00","amount":25,"currency":"USD","category":"travel","employee_id":"e","vendor_id":None,"receipt_references":["receipt-x"],"item_count":1},
            {"event_id":"cl2","company_id":"co","event_type":"EXPENSE_CLAIM","event_timestamp":"2025-01-02T10:00:00","amount":25,"currency":"USD","category":"travel","employee_id":"e","vendor_id":None,"receipt_references":["receipt-x"],"item_count":1},
            {"event_id":"iv1","company_id":"co","event_type":"VENDOR_INVOICE","event_timestamp":"2025-01-01T10:00:00","amount":100,"currency":"USD","category":"invoice","employee_id":None,"vendor_id":"v","invoice_number":"INV-X","invoice_line_unit_prices":[10],"invoice_total_quantity":1,"invoice_item_count":1,"vendor_onboarding_date":"2025-01-01T00:00:00"},
            {"event_id":"iv2","company_id":"co","event_type":"VENDOR_INVOICE","event_timestamp":"2025-01-02T10:00:00","amount":150,"currency":"USD","category":"invoice","employee_id":None,"vendor_id":"v","invoice_number":"INV-X","invoice_line_unit_prices":[15],"invoice_total_quantity":1,"invoice_item_count":1,"vendor_onboarding_date":"2025-01-01T00:00:00"},
            {"event_id":"p1","company_id":"co","event_type":"PAYMENT","event_timestamp":"2025-01-01T10:00:00","amount":25,"currency":"USD","category":"invoice","employee_id":"e","vendor_id":"v","beneficiary_id":"v-old","reference_type":"invoice","reference_id":"i","invoice_total":100,"status":"settled"},
            {"event_id":"p2","company_id":"co","event_type":"PAYMENT","event_timestamp":"2025-01-02T10:00:00","amount":10,"currency":"USD","category":"invoice","employee_id":"e","vendor_id":"v","beneficiary_id":"v-new","reference_type":"invoice","reference_id":"i","invoice_total":100,"status":"settled"},
        ]
        rows={r["event_id"]:r for r in build_domain_features(events)}
        self.assertAlmostEqual(rows["ct1"]["amount_to_card_limit"],.6)
        self.assertEqual(rows["ct1"]["cardholder_mismatch"],1)
        self.assertGreater(rows["ct1"]["home_to_merchant_distance_km"],500)
        self.assertEqual(rows["cl2"]["duplicate_receipt_count"],1)
        self.assertEqual(rows["iv2"]["duplicate_invoice_prior_count"],1)
        self.assertEqual(rows["iv2"]["invoice_unit_price_deviation_ratio"],1.5)
        self.assertEqual(rows["p2"]["beneficiary_change"],1)
        self.assertAlmostEqual(rows["p2"]["invoice_outstanding_before"],75)
    def test_split_keeps_timestamps_together_and_orders(self):
        events=[{"event_id":str(i),"event_timestamp":f"2025-01-0{day}T00:00:00"} for day in range(1,6) for i in range(day)]
        split=chronological_split(events,.6,.2)
        ranges=[]; owners={}
        for name in ("train","validation","test"):
            timestamps={x["event_timestamp"] for x in split[name]}
            for stamp in timestamps:
                self.assertNotIn(stamp,owners); owners[stamp]=name
            ranges.extend(sorted(timestamps))
        self.assertEqual(ranges,sorted(ranges))

if __name__=="__main__": unittest.main()
