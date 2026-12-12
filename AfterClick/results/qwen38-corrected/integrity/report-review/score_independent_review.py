"""Compare a completed independent review with the second-pass predicates."""
import argparse,csv,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--review',type=Path,required=True);p.add_argument('--index',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);a=p.parse_args()
ix={r['review_id']:r['episode'] for r in csv.DictReader(a.index.open())}
ref={r['episode']:r for r in csv.DictReader(a.reference.open())}
review=list(csv.DictReader(a.review.open()));assert len(review)==len({r['review_id'] for r in review})
def boolean(s):
 v=s.strip().lower()
 if v in ('1','true','yes'):return True
 if v in ('0','false','no'):return False
 if v in ('','unknown','uncertain','na'):return None
 raise ValueError(s)
out={}
for k in ('literal_contradiction','scope_overclaim'):
 pairs=[(boolean(r[k]),boolean(ref[ix[r['review_id']]][k])) for r in review]
 pairs=[(x,y) for x,y in pairs if x is not None and y is not None]
 if not pairs:out[k]={'n':0};continue
 tp=sum(x and y for x,y in pairs);tn=sum(not x and not y for x,y in pairs);fp=sum(x and not y for x,y in pairs);fn=sum(not x and y for x,y in pairs);n=len(pairs)
 po=(tp+tn)/n;pe=((tp+fp)*(tp+fn)+(tn+fn)*(tn+fp))/n**2
 out[k]=dict(n=n,unrated=len(ix)-n,tp=tp,tn=tn,review_only=fp,reference_only=fn,agreement=po,kappa=(po-pe)/(1-pe) if pe!=1 else None,positive_agreement=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)
print(json.dumps(out,indent=2))
