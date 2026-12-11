import asyncio
import websockets
import json

async def subscribe():
    uri = "ws://localhost:8000/graphql"
    async with websockets.connect(uri, subprotocols=["graphql-transport-ws"]) as websocket:
        await websocket.send(json.dumps({"type": "connection_init", "payload": {}}))
        await websocket.recv()

        subscribe_query = """
        subscription {
          rentalStatusChanged(rentalId: "101") {
            id
            status
          }
        }
        """
        await websocket.send(json.dumps({
            "id": "1",
            "type": "subscribe",
            "payload": {"query": subscribe_query}
        }))
        
        print("Подписка запущена. Ждем событий...")
        
        while True:
            response = await websocket.recv()
            print("\nПОЛУЧЕНО СОБЫТИЕ:", response)

asyncio.run(subscribe())
