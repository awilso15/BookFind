"""Evaluation on independently authored relevance judgments (demo only unless replaced)."""
import math

def metrics(ids,qrels,k=10):
    rel=[int(qrels.get(i,0)) for i in ids[:k]]; binary=[x>0 for x in rel]; total=sum(x>0 for x in qrels.values())
    dcg=lambda x:sum((2**r-1)/math.log2(j+2) for j,r in enumerate(x))
    ideal=dcg(sorted(qrels.values(),reverse=True)[:k]); ap=sum(sum(binary[:i+1])/(i+1) for i,v in enumerate(binary) if v)/total if total else 0
    return {'precision@'+str(k):sum(binary)/k,'recall@'+str(k):sum(binary)/total if total else 0,'AP@'+str(k):ap,'MRR@'+str(k):next((1/(i+1) for i,v in enumerate(binary) if v),0),'NDCG@'+str(k):dcg(rel)/ideal if ideal else 0}
