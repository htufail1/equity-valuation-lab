import streamlit as st
import yfinance as yf
import pandas as pd
import math
from valuation import finite, positive, dcf as calculate_dcf, blend
import random
import os
import logging
import time
logging.basicConfig(level=logging.INFO)
logger=logging.getLogger("valuation")
import urllib.request
import csv
import io
import re
import json
from datetime import date
st.set_page_config(page_title="Equity Valuation Lab",layout="wide")
st.markdown("""<style>
[data-testid="stMetric"] {border:1px solid #8a9eb344;border-radius:16px;padding:16px}
.hero {background:linear-gradient(115deg,#101f38,#164c65);color:white;padding:36px 28px;border-radius:20px;margin-bottom:24px}
.hero h1 {color:white;font-size:clamp(30px,5vw,52px);line-height:1.12}
.hero p {color:#d5e8ef;font-size:17px}
</style><div class="hero"><small>EQUITY / VALUATION LAB</small><h1>Understand what a business is worth.</h1><p>Seven valuation methods. Transparent assumptions. One research dashboard.</p></div>""",unsafe_allow_html=True)
st.markdown("[Research dashboard](#research-dashboard) · [Valuation models](#valuation-models) · [Sensitivity](#dcf-sensitivity) · [Data sources](#fundamental-inputs)")
st.sidebar.header("Research navigation")
st.sidebar.markdown("[Dashboard](#research-dashboard)\n\n[Data reliability](#reliable-financial-data)\n\n[Valuation](#valuation-models)\n\n[Scenarios](#scenario-analysis)\n\n[Research assistant](#ai-powered-research-assistance)\n\n[Research tools](#research-tools)\n\n[Operations](#production-infrastructure)")
st.header("Research dashboard")
st.caption("Fundamental valuation • Research estimates, not investment advice")
def sec_json(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Equity Valuation Lab research contact research@example.com"})
    with urllib.request.urlopen(req,timeout=12) as response:
        return json.load(response)
@st.cache_data(ttl=86400)
def sec_symbols():
    return sec_json("https://www.sec.gov/files/company_tickers.json")
def sec_fundamentals(ticker):
    match=next((x for x in sec_symbols().values() if x["ticker"]==ticker),None)
    if not match:return {}
    doc=sec_json("https://data.sec.gov/api/xbrl/companyfacts/CIK"+str(match["cik_str"]).zfill(10)+".json")
    facts=doc["facts"].get("us-gaap",{})
    def latest(tags,unit="USD",annual=False):
        candidates=[]
        for tag in tags:
            for x in facts.get(tag,{}).get("units",{}).get(unit,[]):
                if x.get("form") not in ("10-K","10-Q"):continue
                if annual:
                    if not x.get("start"):continue
                    if not 330<=(date.fromisoformat(x["end"])-date.fromisoformat(x["start"])).days<=400:continue
                elif x.get("start"):continue
                candidates.append(x)
        return max(candidates,key=lambda x:(x["end"],x.get("filed","")))["val"] if candidates else None
    shares=latest(["CommonStockSharesOutstanding"],"shares")
    if not shares:
        entries=doc["facts"].get("dei",{}).get("EntityCommonStockSharesOutstanding",{}).get("units",{}).get("shares",[])
        if entries:shares=max(entries,key=lambda x:(x["end"],x.get("filed","")))["val"]
    rev=latest(["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet"],annual=True)
    ocf=latest(["NetCashProvidedByUsedInOperatingActivities"],annual=True)
    capex=latest(["PaymentsToAcquirePropertyPlantAndEquipment"],annual=True)
    equity=latest(["StockholdersEquity"])
    cash=latest(["CashAndCashEquivalentsAtCarryingValue"])
    debt=latest(["LongTermDebtCurrent","LongTermDebtAndFinanceLeaseObligationsCurrent"])
    longdebt=latest(["LongTermDebtNoncurrent","LongTermDebtAndFinanceLeaseObligationsNoncurrent"])
    return dict(longName=doc.get("entityName",ticker),currency="USD",fundamentalSource="SEC annual filings and latest balance sheet; not TTM",sharesOutstanding=shares,revenuePerShare=rev/shares if rev is not None and shares else None,freeCashflow=ocf-capex if ocf is not None and capex is not None else None,bookValue=equity/shares if equity is not None and shares else None,totalCash=cash,totalDebt=debt+longdebt if debt is not None and longdebt is not None else None,trailingEps=latest(["EarningsPerShareDiluted"],"USD/shares",True),dividendRate=latest(["CommonStockDividendsPerShareDeclared"],"USD/shares",True))
@st.cache_data(ttl=900)
def load(ticker):
    stock = yf.Ticker(ticker)
    data = {}
    try:
        data.update(stock.info or {})
    except Exception:
        pass
    if not any(positive(data.get(k)) for k in ("currentPrice","regularMarketPrice")):
        try:
            price = float(stock.fast_info["last_price"])
            if math.isfinite(price) and price > 0:
                data["currentPrice"] = price
        except Exception:
            pass
    if not any(positive(data.get(k)) for k in ("currentPrice","regularMarketPrice")):
        try:
            hist = stock.history(period="5d", auto_adjust=False)
            data["currentPrice"] = float(hist["Close"].dropna().iloc[-1])
        except Exception:
            pass
    if any(positive(data.get(k)) for k in ("currentPrice","regularMarketPrice")):
        data["priceSource"]="Yahoo Finance quote or recent close"
    else:
        try:
            url="https://stooq.com/q/l/?s="+ticker.lower()+".us&f=sd2t2ohlcv&h&e=csv"
            req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req,timeout=12) as response:
                row=next(csv.DictReader(io.StringIO(response.read().decode())))
            price=float(row["Close"])
            if math.isfinite(price) and price>0:
                data["currentPrice"]=price
                data["priceSource"]="Stooq closing price "+row.get("Date","")
                data["quoteDate"]=row.get("Date")
        except Exception:
            pass
    if not data.get("freeCashflow") or not data.get("sharesOutstanding"):
        try:
            sec=sec_fundamentals(ticker)
            if sec.get("sharesOutstanding") and sec.get("freeCashflow") is not None:
                for key in ["sharesOutstanding","revenuePerShare","freeCashflow","bookValue","totalCash","totalDebt","trailingEps","dividendRate","ebitda","earningsGrowth"]:
                    data.pop(key,None)
                data.update(sec)
        except Exception:
            pass
    return data
ticker=st.text_input("Ticker","NVDA").strip().upper()
if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,11}",ticker):
    st.warning("Enter a valid US stock ticker.");st.stop()
if st.button("Refresh market data"):
    load.clear()
started=time.monotonic()
try:
    d=load(ticker)
except Exception as e:
    st.error("Market data unavailable. Try again later."); st.stop()
latency=time.monotonic()-started
logger.info("ticker=%s retrieval_seconds=%.3f fields=%d",ticker,latency,len(d))
def num(k):
    v=d.get(k)
    return float(v) if finite(v) else None
p=next((num(k) for k in ("currentPrice","regularMarketPrice") if positive(num(k))),None)
if d.get("currency") not in (None,"USD") or d.get("financialCurrency") not in (None,"USD"):
    st.error("Non-USD financial data is not supported by this model.");st.stop()
if not d.get("currency"):st.warning("Quote currency not independently verified.")
if d.get("quoteDate"):
    try:
        if (date.today()-date.fromisoformat(d["quoteDate"])).days>7:
            st.warning("Backup quote is older than seven days.");p=None
    except ValueError:p=None
st.caption("Price source: "+d.get("priceSource","Unavailable")+" | Fundamentals: "+d.get("fundamentalSource","Yahoo Finance where available"))
if not p or p<=0:
    st.warning("Yahoo Finance quote unavailable. Enter a verified price manually or refresh.")
    p=st.number_input("Manual market price",min_value=0.0,value=0.0)
    if p<=0: st.stop()
if not d.get("forwardEps") or not d.get("freeCashflow") or not d.get("sharesOutstanding"):
    st.warning("Some fundamentals are unavailable. Enter verified inputs below; blank values remain excluded.")
    with st.expander("Manual fundamental inputs",expanded=True):
        for key,label in [("sharesOutstanding","Shares outstanding"),("freeCashflow","Annual free cash flow"),("revenuePerShare","Revenue per share"),("forwardEps","Forward EPS"),("trailingEps","Trailing EPS"),("bookValue","Book value per share"),("totalDebt","Total debt"),("totalCash","Total cash"),("ebitda","EBITDA"),("dividendRate","Annual dividend per share"),("beta","Beta"),("earningsGrowth","Earnings growth (decimal)")]:
            if not finite(d.get(key)):
                raw=st.text_input(label,key=ticker+key)
                if raw.strip():
                    try:
                        val=float(raw.replace(",",""))
                        if math.isfinite(val): d[key]=val
                    except ValueError:
                        st.warning("Invalid number: "+label)
shares=num("sharesOutstanding")
if not positive(shares):shares=None
fcf=num("freeCashflow")
f=fcf/shares if fcf is not None and shares else None
sales=num("revenuePerShare")
eps=num("forwardEps")
trailing=num("trailingEps")
bv=num("bookValue")
debt=num("totalDebt")
cash=num("totalCash")
nd=(debt-cash)/shares if debt is not None and cash is not None and shares else None
ebitda=num("ebitda")
div=num("dividendRate")
beta=num("beta")
growth=num("earningsGrowth")
st.subheader(d.get("longName",ticker))
a,b,c=st.columns(3)
r=a.number_input("Cost of equity (%)",1.,50.,float(round(min(50,max(1,4.3+(beta if beta is not None else 1)*4.3)),2)))/100
g=b.number_input("Five-year FCF growth (%)",-50.,100.,15.)/100
t=c.number_input("Terminal growth (%)",0.,10.,3.)/100
a,b,c=st.columns(3)
ps=a.number_input("Target EV/sales",0.1,100.,9.)
pe=b.number_input("Target forward P/E",0.1,150.,31.2)
em=c.number_input("Target EV/EBITDA",0.1,100.,15.)
if r<=t:
    st.error("Cost of equity must exceed terminal growth.");st.stop()
def dcf(rate,gr):
    return calculate_dcf(f,rate,gr,t)
rows=[]
def add(name,v,a,q,formula,reason="",primary=False):
    valid=v is not None and math.isfinite(v) and v>0 and not reason
    rows.append(dict(Model=name,Value=v,Applicability=a,Reliability=q,Formula=formula,Reason=reason or ("" if valid else "Missing or nonpositive inputs"),Raw=a*a*q*(1.2 if primary else 1) if valid else 0))
add("DCF (FCFE proxy)",dcf(r,g),.9,.7,"PV of 5-year FCF/share + terminal value",primary=True)
add("EV/Sales",sales*ps-nd if sales is not None and nd is not None else None,.85,.65,"Sales/share × EV/Sales − net debt/share",primary=True)
add("Forward P/E",eps*pe if eps and eps>0 else None,.7,.55,"Forward EPS × target P/E")
add("Dividend discount",div*(1+t)/(r-t) if div and div>0 else None,.3,.6,"Dividend × (1+g)/(r−g)","Low payout" if not div or div/p<.01 else "")
add("EV/EBITDA",ebitda*em/shares-nd if ebitda and shares and nd is not None else None,.7,.6,"EBITDA/share × multiple − net debt/share","Excluded to avoid correlated enterprise multiples" if sales and nd is not None else "")
add("Peter Lynch",trailing*growth*100 if trailing and growth and 0<growth<=.25 else None,.4,.4,"Trailing EPS × earnings growth percent","Growth outside 0–25% range" if growth is None or not 0<growth<=.25 else "")
add("Residual income",bv+(trailing-r*bv)/(r-t) if bv and trailing else None,.4,.5,"Book value + (EPS − cost of equity × book value)/(r−g)")
result=blend(rows)
if result is None:st.error("Insufficient validated fundamentals");st.stop()
fair,confidence,eligible=result
a,b,c,e=st.columns(4)
a.metric("Market price",f"${p:,.2f}")
b.metric("Composite fair value",f"${fair:,.2f}")
c.metric("Upside / downside",f"{fair/p-1:+.1%}")
e.metric("Confidence",f"{confidence:.0f}/100")
st.write(f"Illustrative 20–30% discount range: ${fair*.7:.2f}–${fair*.8:.2f} | 3-year convergence: {(fair/p)**(1/3)-1:+.1%} | 5-year: {(fair/p)**.2-1:+.1%}")
st.header("Reliable financial data")
required=["sharesOutstanding","freeCashflow","revenuePerShare","forwardEps","trailingEps","bookValue","totalDebt","totalCash","ebitda","dividendRate","beta","earningsGrowth"]
coverage=sum(d.get(k) is not None for k in required)/len(required)
st.progress(coverage,text=f"Fundamental input coverage: {coverage:.0%}")
st.dataframe(pd.DataFrame([{"Field":k,"Available":d.get(k) is not None,"Value":d.get(k)} for k in required]),hide_index=True)
st.header("Valuation models")
st.caption("Advanced valuation intelligence")
st.bar_chart(pd.DataFrame([{"Model":x["Model"],"Estimated value":x["Value"]} for x in rows if x["Weight"]]).set_index("Model"))
st.dataframe(pd.DataFrame(rows),hide_index=True,column_config={"Value":st.column_config.NumberColumn(format="$%.2f"),"Weight":st.column_config.NumberColumn(format="percent")})
st.caption("Score = applicability² × reliability × primary boost (1.2) × agreement taper. Agreement = 1/(1+absolute log distance from median). Weights normalized across eligible models. Confidence is heuristic, not a probability.")
st.header("Scenario analysis")
scenarios=pd.DataFrame([{"Scenario":label,"FCF growth":gr,"Discount rate":rr,"DCF value":dcf(rr,gr)} for label,gr,rr in [("Bear",g-.05,r+.02),("Base",g,r),("Bull",g+.05,max(t+.005,r-.02))]])
st.dataframe(scenarios,hide_index=True,column_config={"FCF growth":st.column_config.NumberColumn(format="percent"),"Discount rate":st.column_config.NumberColumn(format="percent"),"DCF value":st.column_config.NumberColumn(format="$%.2f")})
st.subheader("Monte Carlo DCF")
vol=st.slider("Growth uncertainty (percentage points)",1,30,10)/100
ratevol=st.slider("Discount rate uncertainty (percentage points)",1,10,2)/100
rng=random.Random(42)
sim=[]
for _ in range(1000):
    gr=max(-.9,min(2,rng.gauss(g,vol)))
    rr=rng.gauss(r,ratevol)
    if rr<=t+.005:continue
    v=dcf(rr,gr)
    if v is not None and math.isfinite(v):sim.append(v)
if sim:
    q=pd.Series(sim).quantile([.1,.5,.9])
    a,b,c=st.columns(3)
    for col,label,v in zip([a,b,c],["10th percentile","Median","90th percentile"],q):col.metric(label,f"${v:,.2f}")
    bins=pd.cut(pd.Series(sim),bins=25,duplicates="drop").value_counts(sort=False)
    st.bar_chart(pd.DataFrame({"Count":bins.values},index=bins.index.astype(str)))
    st.caption(f"{len(sim)} accepted simulations of 1,000; invalid discount rates excluded. Assumed normal independent inputs, not calibrated probabilities.")
st.subheader("Reverse DCF")
lo,hi=-.9,2.0
if dcf(r,lo) is not None and dcf(r,lo)<=p<=dcf(r,hi):
    for _ in range(70):
        mid=(lo+hi)/2
        if dcf(r,mid)<p:lo=mid
        else:hi=mid
    st.metric("Implied five-year annual FCF growth",f"{(lo+hi)/2:.1%}")
else:st.caption("Reverse DCF unavailable within the search range.")
st.subheader("DCF sensitivity")
st.dataframe(pd.DataFrame({f"{gr:.1%}":[dcf(rr,gr) for rr in [r-.02,r,r+.02]] for gr in [g-.05,g,g+.05]},index=[f"{rr:.1%}" for rr in [r-.02,r,r+.02]]))
st.header("Research report")
report=pd.DataFrame(rows)
st.download_button("Download valuation models (CSV)",report.to_csv(index=False),file_name=ticker+"_valuation.csv",mime="text/csv")
st.write(f"{len(eligible)} of 7 models eligible. Composite value is {fair/p-1:+.1%} relative to the reference price. Model disagreement and missing inputs reduce confidence.")
st.subheader("Fundamental inputs")
st.json({"currency":d.get("currency"),"FCF/share":f,"Sales/share":sales,"Forward EPS":eps,"Trailing EPS":trailing,"Book value/share":bv,"Net debt/share":nd,"Beta":beta,"Earnings growth":growth,"Annual dividend":div,"Analyst target (excluded)":num("targetMeanPrice")})
st.caption("Sources: Yahoo Finance, Stooq and SEC company facts; cached 15 minutes. SEC annual figures are not necessarily TTM or split-adjusted. Quotes may be delayed. Missing data is excluded rather than imputed. FCF is a proxy, not verified FCFE. Multiples and growth are editable assumptions, not independently calibrated. Currency consistency is not independently verified.")

st.header("AI-powered research assistance")
st.caption("Optional AI uses only the displayed research inputs. Without a configured API key, the deterministic research summary remains available.")
st.write(f"Model range: ${min(eligible):,.2f} to ${max(eligible):,.2f}. Data coverage: {coverage:.0%}. The composite is sensitive to the assumed growth, discount rate and multiples.")
question=st.text_area("Ask about the valuation", "Explain the model disagreement and key risks.")
if st.button("Generate AI research",disabled=os.environ.get("ENABLE_PUBLIC_AI")!="1"):
    # Public AI is disabled unless the owner explicitly enables it.
    key=os.environ.get("OPENAI_API_KEY")
    if not key:
        try:key=st.secrets.get("OPENAI_API_KEY")
        except Exception:pass
    if not key:st.info("AI provider not configured. The owner must add a server-side API key; requests may incur charges.")
    else:
        try:
            payload={"model":"gpt-4.1-mini","input":"Explain the supplied financial estimates, identify limitations, do not invent facts or recommend trades. "+json.dumps({"ticker":ticker,"price":p,"fair":fair,"confidence":confidence,"models":rows,"question":question[:1000]},default=str),"max_output_tokens":600}
            req=urllib.request.Request("https://api.openai.com/v1/responses",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=30) as response: result=json.load(response)
            st.write("\n".join(c["text"] for item in result.get("output",[]) for c in item.get("content",[]) if c.get("type")=="output_text"))
        except Exception:st.error("AI request failed. Check provider configuration and quota.")
st.header("Research tools")
if "watchlist" not in st.session_state:st.session_state.watchlist=[]
if st.button("Add current ticker to watchlist") and ticker not in st.session_state.watchlist:st.session_state.watchlist.append(ticker)
st.write("Session watchlist: "+(", ".join(st.session_state.watchlist) or "Empty"))
if st.button("Clear watchlist"):st.session_state.watchlist=[]
@st.cache_data(ttl=900)
def history(symbol):
    return yf.Ticker(symbol).history(period="1y",auto_adjust=False)
if st.button("Load historical price chart"):
    try:
        hist=history(ticker)
        if hist.empty:st.warning("Historical prices unavailable.")
        else:st.line_chart(hist["Close"])
    except Exception:st.warning("Historical prices unavailable.")
peers=st.text_input("Compare or screen up to five US tickers", "AAPL,MSFT,AMD")
if st.button("Run comparison"):
    comparison=[]
    for symbol in list(dict.fromkeys(x.strip().upper() for x in peers.split(",") if re.fullmatch(r"[A-Za-z][A-Za-z0-9.-]{0,11}",x.strip())))[:5]:
        try:
            data=load(symbol)
            price=data.get("currentPrice") or data.get("regularMarketPrice")
            forward=data.get("forwardEps")
            value=forward*pe if isinstance(forward,(int,float)) and forward>0 else None
            comparison.append({"Ticker":symbol,"Price":price,"Forward EPS":forward,"Forward P/E model value":value,"Model upside":value/price-1 if value is not None and price and price>0 else None})
        except Exception:comparison.append({"Ticker":symbol,"Status":"Unavailable"})
    st.dataframe(pd.DataFrame(comparison),hide_index=True)
    st.caption("Single-model comparison using the same target P/E, not the full composite screener.")
st.header("Production infrastructure")
st.write({"retrieval_seconds":round(latency,3),"input_coverage":coverage,"eligible_models":len(eligible),"cache_ttl_seconds":900,"hosting":"Streamlit Community Cloud","watchlist_storage":"session only"})
st.caption("Operational metrics are request-local. Persistent monitoring, database and distributed rate limiting are not configured.")
