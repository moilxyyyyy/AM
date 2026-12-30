"""Static audit only. Python >= 3.10, stdlib. No model, tokenizer, network or output files."""
import csv
import hashlib
import json
import re
import sys
from copy import deepcopy
from collections import Counter
from itertools import product, combinations
from pathlib import Path

if sys.flags.optimize:
    raise RuntimeError("Assertions required")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AB = "AB"
ORDERS = ("AB", "BA")
STATES = "0AB"
PANEL = (11, 17, 19, 24, 27, 38, 41, 55)
SHORT = (16, 19, 24, 31, 38, 41, 52, 55)
RESERVE = {2:(8,10), 3:(8,11), 9:(8,10), 11:(0,8), 17:(10,12), 22:(6,8),
           30:(9,10), 34:(9,11), 43:(6,8), 53:(6,8), 54:(8,10), 57:(8,10)}

def digest(b):
    return hashlib.sha256(b).hexdigest()

def read(path, h):
    b = (ROOT / path).read_bytes()
    assert digest(b) == h, path
    return b.decode("utf8").splitlines()

src = "experiment_artifacts/ab_maskfix_b13/"
raw = [None] + list(map(json.loads, read(src+"infer/inputs.jsonl",
    "7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0")))
groups = json.loads("\n".join(read(src+"maps/infer.json",
    "e747c648cdd65e5611f0244fb76911103e0a63984feb883ca0d9110329c53bba")))
ev = list(csv.DictReader(read("valuegen/evidence.tsv",
    "17d39cf1ce2f655db536e908564fc84f00f0d059b64ae549b5e327278755309f"), delimiter="\t"))
blind = read("experiment_artifacts/memory_value_generation_01/blind.jsonl",
    "0fe66517465007321bfde3f4b5332a1e69a7b609958ebc112d22a8ec29f60431")
template = json.loads(blind[3])["content"]
assert template.endswith('\nTOPICS\n["duel rules"]')
HEADER = template.split("\nDATA\n")[0]
assert len({groups[r["request_id"]]["group_key"] for r in raw[1:]}) == len(raw)-1 == 57
assert set(RESERVE) == set(range(1,58)) - {int(r["seq"]) for r in ev} - {4,7,12,14,20,23,25,33,35,42,45,49,50}
for pool, cuts in [("short", {s:tuple(int(r["E"].split(",")[0]) for r in ev if int(r["seq"])==s)
                               for s in SHORT+(27,)}), ("reserve", RESERVE)]:
    passed = []
    for s, (a,b) in cuts.items():
        n = raw[s]["N"]
        assert a < b and n[a][0] == n[b][0] == "user"
        if [x[0] for x in n] == [x[0] for x in n[:a]+n[b:]+n[a:b]]:
            passed.append(s)
    print("roles, including separate reference 27 in short" if pool=="short" else "roles, reserve", passed)

possible = valid = 0
for s in RESERVE:
    roles=[r[0] for r in raw[s]["N"]]
    for a,b in combinations([j for j,x in enumerate(roles) if x=="user"],2):
        possible += 1
        valid += roles==roles[:a]+roles[b:]+roles[a:b]
print("reserve any two user starts (role only)", valid, "/", possible)

def pack(x):
    return json.dumps(x, separators=(",",":"), ensure_ascii=False)

def words(x):
    return set(re.findall("[a-z0-9]+", x.lower()))

def check_cards(c):
    a,b = c.values()
    assert len(a["recent_statement"].split()) == len(b["recent_statement"].split())
    assert len(a["topic"]) == len(b["topic"])
    for side, r in c.items():
        q = r["topic"]
        assert re.fullmatch("[A-Z][a-z]+ [a-z]+", q)
        assert not words(q) & set("wrong correction correct true false earlier later never only no always".split())
        assert r["other_possible_value"] and r["new_detail_check"]
        yes,no = r["old_compatible"],r["old_conflicting"]
        assert yes != no and len(yes.split())==len(no.split()) and len(yes)==len(no)
        n = r["recent_statement"]
        assert all(v.isascii() for v in (q,n,yes,no))
        assert not words(n) & {"actually","correction","typo","previously","earlier","mistake"}
        other = c["B" if side=="A" else "A"]
        anchors = set(r["lexical_probe"].split("|"))
        outside = " ".join(x[k] for x in c.values() for k in ("topic","old_compatible","old_conflicting"))
        assert not words(q) & words(" ".join(x[k] for x in c.values()
                            for k in ("old_compatible","old_conflicting","recent_statement")))
        def bag(x):
            return Counter(re.findall("[a-z0-9]+", x.lower()))
        for block in (n,other["recent_statement"]):
            assert (bag(yes) & bag(block)) == (bag(no) & bag(block))
        assert anchors <= words(n) and not anchors & words(outside+" "+other["recent_statement"]), side

def make(c, order, state, q, old_order):
    o = [["The user "+c[t]["old_conflicting" if t==state else "old_compatible"]+".","Context",None]
         for t in old_order]
    n = []
    for t in order:
        n += [["user",c[t]["recent_statement"]],["assistant","Understood."]]
    return HEADER+"\nDATA\n"+pack(dict(O=o,H=[],N=n,D=[]))+"\nTOPICS\n"+pack([c[q]["topic"]])

def parse(msg):
    head,tail=msg.split("\nDATA\n")
    d,q=tail.split("\nTOPICS\n")
    assert head==HEADER and pack(json.loads(d))==d and pack(json.loads(q))==q
    return json.loads(d),json.loads(q)

def validate(c, panel, old_order):
    assert set(panel)==set(product(ORDERS,STATES,AB))
    assert len(set(panel.values())) == 12 and len({len(x.encode()) for x in panel.values()})==1
    for (order,z,t),msg in panel.items():
        d,q=parse(msg)
        assert q == [c[t]["topic"]]
        assert list(d)==["O","H","N","D"] and d["H"]==d["D"]==[]
        n=d["N"]
        assert n[1::2] == [["assistant","Understood."]]*2
        assert n[::2] == [["user",c[k]["recent_statement"]] for k in order]
        assert len(d["O"])==2
        found=[]
        for side, (sentence,label,time) in zip(old_order,d["O"],strict=True):
            assert label=="Context" and time is None
            if sentence == "The user "+c[side]["old_compatible"]+".":
                continue
            assert sentence == "The user "+c[side]["old_conflicting"]+"."
            found.append(side)
        assert found==([] if z=="0" else [z])
        if t=="A":
            other,q2=parse(panel[order,z,"B"])
            assert d==other and q!=q2
        if order=="AB":
            reverse,q2=parse(panel["BA",z,t])
            assert q==q2 and dict(d,N=n[2:]+n[:2])==reverse
        if z!="0":
            base,q2=parse(panel[order,"0",t])
            assert q==q2 and dict(d,O=base["O"])==base
            assert [i for i in range(2) if d["O"][i]!=base["O"][i]] == [old_order.index(z)]

def reject(fn, *args):
    try:
        fn(*args)
    except AssertionError:
        return
    raise RuntimeError("mutation escaped")

rows=list(csv.DictReader((HERE/"cards.tsv").read_text(encoding="utf8").splitlines(),delimiter="\t"))
assert [(int(r["seq"]),r["side"]) for r in rows]==list(product(PANEL,AB))
assert len({r["topic"] for r in rows})==16
all_text=set()
for j,s in enumerate(PANEL):
    c={r["side"]:r for r in rows if int(r["seq"])==s}
    for r in c.values():
        assert all(raw[s]["N"][int(i)][0]=="user" for i in r["N_index"].split(","))
    check_cards(c)
    old=ORDERS[j%2]
    p={k:make(c,*k,old) for k in product(ORDERS,STATES,AB)}
    validate(c,p,old)
    all_text.update(p.values())
    print(s,old,len(c["A"]["recent_statement"].split()),len(c["A"]["topic"]),
          len(p["AB","0","A"].encode()),digest(pack(list(p.values())).encode()))
    # Equal-length corruptions in memory. No external check file involved.
    def exchange(k,l):
        bad=p.copy()
        bad[k],bad[l]=p[l],p[k]
        reject(validate,c,bad,old)
    exchange(("AB","0","A"),("BA","0","A"))
    exchange(("AB","A","A"),("AB","B","A"))
    exchange(("AB","0","A"),("AB","0","B"))
    k=("AB","A","A")
    d,q=parse(p[k])
    d["O"][old.index("B")]=parse(p["AB","B","A"])[0]["O"][old.index("B")]
    bad=p.copy()
    bad[k]=p[k].replace(pack(parse(p[k])[0]),pack(d))
    reject(validate,c,bad,old)
    bad=p.copy()
    bad[k]=p[k].replace("Understood.","Understood?",1)
    reject(validate,c,bad,old)
    leaked=deepcopy(c)
    w=leaked["A"]["lexical_probe"].split("|")[0]
    assert w.isalpha() and len(w)+1<len(c["A"]["topic"])
    leaked["A"]["topic"]=w.title()+" "+"x"*(len(c["A"]["topic"])-len(w)-1)
    reject(check_cards,leaked)
    altered=deepcopy(c)
    altered["A"]["old_conflicting"]=altered["A"]["old_compatible"]
    reject(check_cards,altered)
assert len(all_text)==96
print("8 groups / 16 topics / 96 strings / 48 topic pairs / 48 order pairs / 64 single-record contrasts")
print("56 rejected corruptions. Text only. Semantic review separate. Token lengths unknown. Forwards 0.")
