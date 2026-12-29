# NEUROFLOW — сервис рендера карточек

Принимает POST /v1/images/generations (формат как у OpenAI), возвращает PNG 1280x720 в base64.

## Локальный тест
```
pip install -r requirements.txt 2>nul
python server.py --port 8790
```
или `docker build -t neuroflow-render . && docker run -p 8790:8790 neuroflow-render`
