from fastapi import FastAPI

app = FastAPI(title='Commitly E2E Demo')

@app.get('/health')
def health():
    return {'status': 'ok'}
