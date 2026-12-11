from contextlib import asynccontextmanager

from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from strawberry.dataloader import DataLoader

from app import db
from app.schema import schema


def get_context():
    return {
        "use_loaders": True,
        "stations": DataLoader(load_fn=db.get_stations),
        "scooters": DataLoader(load_fn=db.get_scooters),
        "items": DataLoader(load_fn=db.get_items_by_rentals),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.create_tables()
    yield
    await db.engine.dispose()


app = FastAPI(title="ЛР6 — прокат самокатов", lifespan=lifespan)
app.include_router(
    GraphQLRouter(schema, context_getter=get_context, graphql_ide="graphiql"),
    prefix="/graphql",
)


@app.get("/health")
async def health():
    return {"status": "ok"}
