"""Shopee 进账报表 API 服务."""
from fastapi import FastAPI
from api import api_router

app = FastAPI(title="Shopee Incomes API", version="0.1.0")
app.include_router(api_router)


if __name__ == "__main__":
    import uvicorn
    print("=" * 45)
    print("  Shopee Incomes API")
    print("=" * 45)
    print(f"  服务地址   → http://localhost:8000")
    print(f"  Swagger 文档 → http://localhost:8000/docs")
    print(f"  ReDoc 文档  → http://localhost:8000/redoc")
    print("=" * 45)
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
