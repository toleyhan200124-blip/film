import uvicorn
import re
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

app = FastAPI()

active_connections = set()

# Начальное состояние комнаты при запуске (фильм по умолчанию)
current_video_state = {
    "type": "kp",  
    "id": "535341", # По умолчанию фильм "1+1"
    "name": "1+1 (Поиск по Кинопоиску)"
}

html_layout = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Наш Приватный Кинотеатр</title>
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0; padding: 0;
            background-color: #0b0d10; color: #ffffff;
            font-family: 'Segoe UI', Roboto, sans-serif;
            display: flex; flex-direction: column; align-items: center; justify-content: center;
            min-height: 100vh; padding: 20px;
        }
        .container { width: 100%; max-width: 960px; text-align: center; }
        h1 { font-size: 24px; margin-bottom: 5px; color: #00ea91; text-shadow: 0 2px 10px rgba(0, 234, 145, 0.2); }
        
        .controls-panel {
            background: #13171e; border: 1px solid #1f2633; border-radius: 10px;
            padding: 15px; margin-bottom: 20px; display: flex; flex-direction: column; gap: 10px; text-align: left;
        }
        .panel-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
        .controls-panel label { font-size: 13px; color: #7a889b; font-weight: bold; width: 100%; }
        input[type="text"] {
            flex: 1; background: #1c2331; border: 1px solid #2c374c; border-radius: 6px;
            padding: 8px 12px; color: #fff; font-size: 14px; outline: none;
        }
        input[type="text"]:focus { border-color: #00ea91; }
        button {
            background: #00ea91; color: #000; border: none; padding: 8px 16px;
            border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 14px; transition: 0.2s;
        }
        button:hover { background: #00c479; }

        .player-wrapper {
            width: 100%; aspect-ratio: 16 / 9; background: #000;
            border-radius: 12px; overflow: hidden; box-shadow: 0 20px 40px rgba(0, 0, 0, 0.6);
            border: 1px solid #1f2633; position: relative;
        }
        
        iframe { width: 100%; height: 100%; border: none; }
        
        .status-bar {
            margin-top: 15px; font-size: 13px; padding: 6px 14px; border-radius: 20px;
            background: #13171e; display: inline-block; color: #8b949e; border: 1px solid #1f2633;
        }
        .status-online { color: #58a6ff; font-weight: bold; }
        #current-movie-title { color: #00ea91; font-weight: bold; }
    </style>
</head>
<body>

    <div class="container">
        <h1>СИНХРОННЫЙ КИНОТЕАТР 🍿</h1>
        
        <div class="controls-panel">
            <label>Вставьте ссылку на Кинопоиск или ID фильма:</label>
            <div class="panel-row">
                <input type="text" id="kp-input" placeholder="Например: https://www.kinopoisk.ru/film/435/ или просто 435">
                <button id="btn-load-kp">Открыть для двоих</button>
            </div>
            <div style="font-size: 13px; color: #7a889b; margin-top: 5px;">
                Сейчас запущено: <span id="current-movie-title">Загрузка...</span>
            </div>
        </div>
        
        <div id="player-container" class="player-wrapper"></div>
        
        <div class="status-bar" id="ws-status">
            Статус соединения: <span style="color: #ff7b72;">Подключение...</span>
        </div>
    </div>

    <script>
        const statusElement = document.getElementById('ws-status');
        const kpInput = document.getElementById('kp-input');
        const btnLoadKp = document.getElementById('btn-load-kp');
        const movieTitle = document.getElementById('current-movie-title');
        const playerContainer = document.getElementById('player-container');
        
        const wsProtocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
        const socket = new WebSocket(wsProtocol + window.location.host + "/ws-sync");

        function loadKinopoiskPlayer(kpId) {
            // Используем стабильный плеер-балансировщик
            playerContainer.innerHTML = `<iframe src="https://vidsrc.cc/v2/embed/movie/${kpId}" allowfullscreen></iframe>`;
        }

        socket.onmessage = function(event) {
            const message = JSON.parse(event.data);
            
            if (message.type === "init" || message.type === "change_video") {
                movieTitle.innerText = message.name;
                if (message.video_type === "kp") {
                    loadKinopoiskPlayer(message.id);
                }
            }
        };

        socket.onopen = () => {
            statusElement.innerHTML = 'Статус соединения: <span class="status-online">Кинотеатр активен</span>';
        };
        socket.onclose = () => {
            statusElement.innerHTML = 'Статус соединения: <span style="color: #ff7b72;">Связь разорвана</span>';
        };

        btnLoadKp.onclick = () => {
            const rawInput = kpInput.value.trim();
            if (rawInput) {
                const kpId = rawInput.match(/\\d+/);
                if (kpId) {
                    socket.send(JSON.stringify({ 
                        type: "change_video", 
                        video_type: "kp", 
                        id: kpId[0], 
                        name: "Фильм/Сериал [ID: " + kpId[0] + "]" 
                    }));
                    kpInput.value = '';
                } else {
                    alert("Ошибка! Не удалось найти ID фильма в вашей строке.");
                }
            }
        };
    </script>
</body>
</html>
"""

@app.get("/")
async def get_index():
    return HTMLResponse(content=html_layout)

@app.websocket("/ws-sync")
async def websocket_sync_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    
    await websocket.send_json({
        "type": "init", 
        "video_type": current_video_state["type"],
        "id": current_video_state["id"], 
        "name": current_video_state["name"]
    })
    
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "change_video":
                current_video_state["type"] = data["video_type"]
                current_video_state["id"] = data["id"]
                current_video_state["name"] = data["name"]
            
            for client in active_connections:
                if client != websocket:
                    await client.send_json(data)
    except WebSocketDisconnect:
        active_connections.remove(websocket)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)