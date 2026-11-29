"""Run without writing API secrets to disk."""
import os, getpass, uvicorn
if __name__=='__main__':
    os.environ['SEMANTIC_SEARCH']='1'
    print('Advanced RAG: first run downloads the public MiniLM model from Hugging Face.')
    from rag import embeddings
    try: embeddings()
    except Exception as exc:
        print('Embedding model could not load:',type(exc).__name__);raise SystemExit(1)
    if not os.getenv('GEMINI_API_KEY'):
        key=getpass.getpass('Gemini API key (optional; Enter for semantic retrieval only): ').strip()
        if key:os.environ['GEMINI_API_KEY']=key
    print('Open http://127.0.0.1:8000. Ctrl+C stops the server.')
    uvicorn.run('app:app',host='127.0.0.1',port=8000)
