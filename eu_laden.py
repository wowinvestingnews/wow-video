#!/usr/bin/env python3
"""WoW! Investing: Europese jaarcijfers (ESEF) ophalen van filings.xbrl.org en in Supabase zetten.

Stap 1: lijst van verslagen (filings) + bedrijven (LEI, naam, land) bijwerken in eu_filing / eu_bedrijf.
Stap 2: voor verslagen met status 'todo' (boekjaar vanaf MIN_JAAR) het xBRL-JSON-bestand lezen en de
        kerncijfers (IFRS) in eu_cijfers zetten, in de originele munt, met link naar het verslag als bron.
"""
from concurrent.futures import ThreadPoolExecutor
import json, os, sys, time, urllib.request, urllib.parse, datetime as dt

SB = os.environ.get("SUPABASE_URL", "https://pnzwhkmngpgneuebixqf.supabase.co").rstrip("/")
KEY = os.environ["SUPABASE_SERVICE_KEY"]
API = "https://filings.xbrl.org"
MIN_JAAR = int(os.environ.get("MIN_JAAR", "2021"))
MAX_FILINGS = int(os.environ.get("MAX_FILINGS", "1500"))
MAX_MIN = float(os.environ.get("MAX_MINUTEN", "300"))
START = time.time()
UA = {"User-Agent": "WoWInvesting/1.0 (https://wow-investing.com; news@wow-investing.com)", "Accept": "application/vnd.api+json, application/json"}

# metric -> IFRS-concepten (eerste gevonden telt, behalve omzet: grootste van beide)
METRICS = {
    "omzet": (["ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers"], "duur"),
    "bedrijfsresultaat": (["ifrs-full:ProfitLossFromOperatingActivities"], "duur"),
    "nettowinst": (["ifrs-full:ProfitLossAttributableToOwnersOfParent", "ifrs-full:ProfitLoss"], "duur"),
    "winst_per_aandeel": (["ifrs-full:DilutedEarningsLossPerShare", "ifrs-full:BasicEarningsLossPerShare"], "duur"),
    "winst_per_aandeel_basis": (["ifrs-full:BasicEarningsLossPerShare"], "duur"),
    "operationele_kasstroom": (["ifrs-full:CashFlowsFromUsedInOperatingActivities"], "duur"),
    "investeringen": (["ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                       "ifrs-full:PurchaseOfPropertyPlantAndEquipment"], "duur"),
    "dividend_betaald": (["ifrs-full:DividendsPaidClassifiedAsFinancingActivities", "ifrs-full:DividendsPaid"], "duur"),
    "cash": (["ifrs-full:CashAndCashEquivalents"], "moment"),
    "eigen_vermogen": (["ifrs-full:EquityAttributableToOwnersOfParent", "ifrs-full:Equity"], "moment"),
    "totale_activa": (["ifrs-full:Assets"], "moment"),
    "langlopende_schuld": (["ifrs-full:LongtermBorrowings", "ifrs-full:NoncurrentPortionOfNoncurrentBorrowings"], "moment"),
}


def sb(method, path, body=None, prefer=None):
    h = {"apikey": KEY, "Content-Type": "application/json"}
    if not KEY.startswith("sb_"):
        h["Authorization"] = f"Bearer {KEY}"
    if prefer:
        h["Prefer"] = prefer
    data = json.dumps(body).encode() if body is not None else None
    for poging in range(4):
        try:
            req = urllib.request.Request(f"{SB}{path}", data=data, method=method, headers=h)
            with urllib.request.urlopen(req, timeout=120) as r:
                t = r.read()
                return json.loads(t) if t else None
        except urllib.error.HTTPError as e:
            if e.code < 500 or poging == 3:
                raise RuntimeError(f"Supabase {e.code}: {e.read()[:300]!r}")
            time.sleep(3 * (poging + 1))


def haal(url, timeout=120):
    for poging in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404 or poging == 3:
                raise
            time.sleep(5 * (poging + 1))
        except Exception:
            if poging == 3:
                raise
            time.sleep(5 * (poging + 1))


def lijst_bijwerken():
    """Alle verslagen (nieuwste eerst) tot we bekende tegenkomen; eerste keer: alles."""
    bekend = sb("GET", "/rest/v1/eu_filing?select=id&order=id.desc&limit=1")
    hoogste = bekend[0]["id"] if bekend else 0
    url = f"{API}/api/filings?include=entity&sort=-date_added&page%5Bsize%5D=200"
    nieuw = 0
    while url:
        d = haal(url)
        ents = {e["id"]: e for e in d.get("included", []) if e.get("type") == "entity"}
        bedrijven, filings, stop = {}, [], False
        for f in d.get("data", []):
            fid = int(f["id"])
            if hoogste and fid <= hoogste:
                stop = True
                continue
            a = f["attributes"]
            eid = (f.get("relationships", {}).get("entity", {}).get("data") or {}).get("id")
            e = ents.get(eid, {}).get("attributes", {})
            lei = e.get("identifier") or (a.get("fxo_id") or "").split("-")[0]
            if not lei:
                continue
            bedrijven[lei] = {"lei": lei, "naam": e.get("name"), "land": a.get("country")}
            pe = a.get("period_end")
            filings.append({"id": fid, "lei": lei, "fxo_id": a.get("fxo_id"), "land": a.get("country"),
                            "period_end": pe, "date_added": a.get("date_added"),
                            "json_url": (API + a["json_url"]) if a.get("json_url") else None,
                            "report_url": (API + a["report_url"]) if a.get("report_url") else None,
                            "status": "todo" if (pe and int(pe[:4]) >= MIN_JAAR and a.get("json_url")) else "overgeslagen"})
        if bedrijven:
            sb("POST", "/rest/v1/eu_bedrijf?on_conflict=lei", list(bedrijven.values()), "resolution=merge-duplicates,return=minimal")
        if filings:
            sb("POST", "/rest/v1/eu_filing?on_conflict=id", filings, "resolution=ignore-duplicates,return=minimal")
            nieuw += len(filings)
        if stop:
            break
        url = (d.get("links") or {}).get("next")
        if url and url.startswith("/"):
            url = API + url
    print(f"lijst: {nieuw} nieuwe verslagen")


def periode(p):
    """xBRL-JSON: 'YYYY-MM-DDT00:00:00/YYYY-MM-DDT00:00:00' (einde exclusief) of één tijdstip (einde van de dag ervoor)."""
    def d(x):
        x = x.replace("Z", "")
        t = dt.datetime.fromisoformat(x)
        if t.hour == 0 and t.minute == 0:
            t -= dt.timedelta(days=1)  # middernacht = einde van de vorige dag
        return t.date()
    if "/" in p:
        a, b = p.split("/")
        s = dt.datetime.fromisoformat(a.replace("Z", "")).date()
        return s, d(b)
    return None, d(p)


def cijfers_uit(doc, filing):
    feiten = doc.get("facts", {})
    kand = {}  # (metric, type, period_end) -> lijst van (prioriteit, waarde, start, munt, concept)
    for f in feiten.values():
        dims = f.get("dimensions", {})
        concept = dims.get("concept")
        if not concept or not concept.startswith("ifrs-full:"):
            continue
        if any(k not in ("concept", "entity", "period", "unit", "language") for k in dims):
            continue  # alleen totalen, geen uitsplitsingen (segmenten enz.)
        v = f.get("value")
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        unit = dims.get("unit") or ""
        munt = unit.split("/")[0].replace("iso4217:", "") if unit.startswith("iso4217:") else None
        if not munt:
            continue
        try:
            start, eind = periode(dims.get("period", ""))
        except Exception:
            continue
        for metric, (concepten, soort) in METRICS.items():
            if concept not in concepten:
                continue
            if soort == "duur":
                if not start or not (340 <= (eind - start).days <= 380):
                    continue
            elif start is not None:
                continue
            ptype = "jaar" if soort == "duur" else "moment"
            kand.setdefault((metric, ptype, eind), []).append((concepten.index(concept), v, start, munt, concept))
    rijen = []
    for (metric, ptype, eind), lst in kand.items():
        if metric == "omzet":
            best = max(lst, key=lambda x: x[1])
        else:
            best = sorted(lst, key=lambda x: x[0])[0]
        _, v, start, munt, concept = best
        rijen.append({"lei": filing["lei"], "metric": metric, "period_type": ptype,
                      "period_start": start.isoformat() if start else None, "period_end": eind.isoformat(),
                      "value": v, "valuta": munt, "concept": concept, "filing_id": filing["id"],
                      "bron_url": filing.get("report_url")})
    return rijen


def een_verslag(f):
    try:
        rijen = cijfers_uit(haal(f["json_url"], timeout=180), f)
        for i in range(0, len(rijen), 500):
            sb("POST", "/rest/v1/eu_cijfers?on_conflict=lei,metric,period_type,period_end",
               rijen[i:i + 500], "resolution=merge-duplicates,return=minimal")
        body = {"status": "ok" if rijen else "geen_cijfers", "aantal_cijfers": len(rijen), "fout": None}
    except Exception as e:
        body = {"status": "fout", "fout": str(e)[:300]}
    body["verwerkt"] = dt.datetime.utcnow().isoformat() + "Z"
    sb("PATCH", f"/rest/v1/eu_filing?id=eq.{f['id']}", body, "return=minimal")


def volgende():
    """Belgie en Nederland eerst, dan de rest van Europa, Oekraine als laatste. Per groep oud -> nieuw,
    zodat het nieuwste verslag altijd het laatste woord heeft."""
    for filt in ("land=in.(BE,NL)", "land=in.(FR,DE,CH,LU,IE)", "land=neq.UA", "land=eq.UA"):
        r = sb("GET", f"/rest/v1/eu_filing?status=eq.todo&{filt}&select=id,lei,json_url,report_url,period_end&order=date_added.asc&limit=100")
        if r:
            return r
    return []


def verwerk():
    n = 0
    while n < MAX_FILINGS and (time.time() - START) / 60 < MAX_MIN:
        batch = volgende()
        if not batch:
            break
        # verslagen van hetzelfde bedrijf na elkaar, verschillende bedrijven tegelijk (4 tegelijk: rustig voor de bron)
        per = {}
        for f in batch:
            per.setdefault(f["lei"], []).append(f)
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(lambda fs: [een_verslag(f) for f in fs], per.values()))
        n += len(batch)
        print(f"{n} verslagen verwerkt ({(time.time() - START) / 60:.0f} min)", flush=True)
    print(f"klaar: {n} verslagen verwerkt")


if __name__ == "__main__":
    if "--alleen-verwerken" not in sys.argv:
        lijst_bijwerken()
    verwerk()
