FROM python:3.12-slim

ENV PIP_NO_INDEX=1
ENV PIP_FIND_LINKS=/wheels

WORKDIR /app
COPY requirements.txt .

COPY wheels /wheels

RUN pip install --no-cache-dir -r requirements.txt

COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]