import argparse, json, os, re
from pathlib import Path
from rag import domain_retriever, answer, valid_citations
BASE=Path(__file__).parent
DOMAIN='sales'
CASES=[('How do you calculate reorder point?', 'lead-time demand plus safety stock'), ('What is safety stock for forecast uncertainty?', 'buffer for forecast uncertainty'), ('Which forecast horizons are supported?', '7, 15, 30, 60 and 90'), ('What is WAPE forecast error?', 'total absolute forecast error'), ('Does recursive forecasting use future actual sales?', 'do not use future actual sales'), ('Who approves suggested order quantities?', 'planner approval'), ('What is the SKU-101 model evaluation WAPE?', '29.96%'), ('What should planning report record?', 'forecast horizon')]
def evaluate(semantic=False,llm=False):
    if semantic:os.environ['SEMANTIC_SEARCH']='1'
    if DOMAIN=='document':
        from engine import demo_index
        retriever=demo_index(semantic).retriever
    else:retriever=domain_retriever(BASE,DOMAIN,semantic=semantic)
    rows=[]
    for question,expected in CASES:
        hits=retriever.search(question);r=answer(question,retriever,llm)
        norm=lambda s:expected.lower() in s.lower()
        cited={int(x) for x in re.findall(r'\[(\d+)\]',r['answer'])}
        rows.append({'question':question,'expected':expected,'hit_at_1':bool(hits and norm(hits[0]['text'])),'hit_at_4':any(norm(h['text']) for h in hits),'answer_match':norm(r['answer']),'citation_ids_valid':valid_citations(r['answer'],hits),'expected_evidence_cited':any(h['id'] in cited and norm(h['text']) for h in hits),'answer_mode':r['mode']})
    n=len(rows)
    return {'backend':retriever.backend,'generation_requested':llm,'generated_answers':sum(r['answer_mode'].startswith('Gemini RAG') for r in rows),'dataset':'Hand-written fictional policy and evaluation questions, not an external benchmark.','cases':rows,**{key:sum(r[key] for r in rows)/n for key in ('hit_at_1','hit_at_4','answer_match','citation_ids_valid','expected_evidence_cited')}}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--semantic',action='store_true');p.add_argument('--llm',action='store_true');args=p.parse_args()
    if args.llm and not os.getenv('GEMINI_API_KEY'):p.error('Set GEMINI_API_KEY first')
    result=evaluate(args.semantic,args.llm);name='rag_evaluation'+('_semantic' if args.semantic else '')+('_live' if args.llm else '')+'.json';(BASE/'artifacts'/name).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
