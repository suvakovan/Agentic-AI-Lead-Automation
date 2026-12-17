"""Synthetic payloads shared by the demo and evaluation. No labels are passed to the app."""
import json
from pathlib import Path
from app.schema import Instagram,Website

INPUTS=json.loads(Path(__file__).with_name("inputs.json").read_text("utf8"))
ORIGINAL={"D1":"H1","D2":"W1","D3":"C1","D4":"H1"}
NAMES={"H1":"Mira Rao","W1":"Ishan Das","C1":"Neha Jain","S1":"Alex Lee","N1":"Dev Iyer","S6":"Kim Shah"}

def sample(case):
    if case in ("D2","D4"):
        return sample(ORIGINAL[case])
    key=ORIGINAL.get(case,case)
    index=list(INPUTS).index(key)
    ig=index%2==0
    if case in ("D1","D3"):
        ig=not ig
    if case=="A3":
        ig=False
    person={"name":NAMES.get(key,"Visitor "+str(index+1)),"email":"demo"+str(index+1)+"@example.test"}
    if case=="A3":
        person={}
    if key=="C1":
        person.pop("email")
        person["phone"]="+91 90000 00000" if ig else "9000000000"
    if case=="D1":
        person["email"]=person["email"].upper()
    if ig:
        return Instagram(mid="ig-"+case,sender={**person,"username":"demo_"+str(index+1)},text=INPUTS[case])
    return Website(submission_id="web-"+case,form={**person,"message":INPUTS[case]})
