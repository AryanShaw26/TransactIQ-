"""Dedicated deterministic mutators for the fifteen synthetic scenarios."""
from __future__ import annotations
import datetime as dt
from typing import Any

SCENARIO_INFO={
"F01":("duplicate_invoice","VENDOR_INVOICE"),"F02":("duplicate_claim","EXPENSE_CLAIM"),"F03":("split_purchase","CARD_TRANSACTION"),"F04":("unauthorized_vendor","PAYMENT"),"F05":("new_vendor_activity","VENDOR_INVOICE"),"F06":("employee_spike","CARD_TRANSACTION"),"F07":("velocity_burst","CARD_TRANSACTION"),"F08":("off_hours","PAYMENT"),"F09":("card_misuse","CARD_TRANSACTION"),"F10":("limit_manipulation","CARD_TRANSACTION"),"F11":("inflated_invoice","VENDOR_INVOICE"),"F12":("duplicate_payment","PAYMENT"),"F13":("employee_vendor_collusion","PAYMENT"),"F14":("impossible_travel","CARD_TRANSACTION"),"F15":("unusual_payment","PAYMENT")}

def f01(r:dict[str,Any],k:str,c:str)->None:r["invoice_number"]="SYN-DUP-"+str(r.get("invoice_id"));r["duplicate_submission_flag"]=True
def f02(r:dict[str,Any],k:str,c:str)->None:r["duplicate_of"]="prior_claim_same_employee";r["duplicate_claim_flag"]=True
def f03(r:dict[str,Any],k:str,c:str)->None:r["split_purchase_pattern"]=True;r["split_group_id"]=c
def f04(r:dict[str,Any],k:str,c:str)->None:r["beneficiary_id"]="VE-UNAUTHORIZED-SYNTHETIC";r["unauthorized_beneficiary"]=True
def f05(r:dict[str,Any],k:str,c:str)->None:r["new_vendor_risk_days"]=2
def f06(r:dict[str,Any],k:str,c:str)->None:r["amount"]=round(float(r.get("amount",r.get("total_amount",100)))*3,2);r["employee_spend_spike"]=True
def f07(r:dict[str,Any],k:str,c:str)->None:r["burst_group"]=c;r["burst_indicator"]=True
def f08(r:dict[str,Any],k:str,c:str)->None:
    r["off_hours_injected"]=True
    field="timestamp" if k=="CARD_TRANSACTION" else "payment_date" if k=="PAYMENT" else "invoice_date" if k=="VENDOR_INVOICE" else "claim_date"
    stamp=dt.datetime.fromisoformat(r[field]);r[field]=stamp.replace(hour=2,minute=15).isoformat()
def f09(r:dict[str,Any],k:str,c:str)->None:r["card_misuse_pattern"]="employee_card_context_mismatch"
def f10(r:dict[str,Any],k:str,c:str)->None:r["limit_manipulation_flag"]=True;r["submitted_limit_override"]=True
def f11(r:dict[str,Any],k:str,c:str)->None:r["inflated_total_flag"]=True;r["total_amount"]=round(float(r["total_amount"])*1.5,2)
def f12(r:dict[str,Any],k:str,c:str)->None:r["duplicate_payment_pattern"]=True;r["duplicate_reference_attempt"]=True
def f13(r:dict[str,Any],k:str,c:str)->None:r["collusion_pattern"]=True;r["employee_vendor_repeat_pattern"]=True
def f14(r:dict[str,Any],k:str,c:str)->None:r["impossible_travel_pattern"]=True;r["travel_gap_minutes"]=15
def f15(r:dict[str,Any],k:str,c:str)->None:r["unusual_payment_pattern"]=True;r["amount"]=round(float(r.get("amount",100))*8,2)

GENERATORS={f"F{i:02}":fn for i,fn in enumerate((f01,f02,f03,f04,f05,f06,f07,f08,f09,f10,f11,f12,f13,f14,f15),1)}
def inject(scenario_id:str,row:dict[str,Any],event_type:str,case_id:str)->None:
    """Apply one scenario's record mutation. Call only after the record is selected."""
    GENERATORS[scenario_id](row,event_type,case_id)
