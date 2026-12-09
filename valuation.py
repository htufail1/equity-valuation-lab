import math
from statistics import median
def finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def positive(v):
    return finite(v) and v>0
def dcf(f,rate,growth,terminal):
    if not all(finite(x) for x in (f,rate,growth,terminal)) or f<=0 or rate<=max(terminal,-1) or growth<=-1 or terminal<=-1:return None
    try:
        flows=[f*(1+growth)**i for i in range(1,6)]
        v=sum(x/(1+rate)**i for i,x in enumerate(flows,1))+flows[-1]*(1+terminal)/(rate-terminal)/(1+rate)**5
        return v if positive(v) else None
    except (OverflowError,ZeroDivisionError):return None
def blend(rows):
    eligible=[x["Value"] for x in rows if positive(x["Value"]) and positive(x["Raw"])]
    if not eligible:return None
    m=median(eligible)
    for x in rows:
        x["Agreement"]=1/(1+abs(math.log(x["Value"])-math.log(m))) if positive(x["Raw"]) and positive(x["Value"]) else 0
        x["Score"]=x["Raw"]*x["Agreement"] if x["Agreement"] else 0
    total=sum(x["Score"] for x in rows)
    for x in rows:x["Weight"]=x["Score"]/total
    fair=sum(x["Value"]*x["Weight"] for x in rows if x["Weight"])
    confidence=100*sum(x["Weight"]*x["Reliability"]*x["Agreement"] for x in rows)*min(1,len(eligible)/3)
    return fair,confidence,eligible
