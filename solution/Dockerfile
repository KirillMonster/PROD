FROM python:3.12.1-alpine3.19

WORKDIR /app

# RUN apk add --no-cache curl
RUN apk add --no-cache curl gcc musl-dev libffi-dev python3-dev

COPY solution/requirements.txt requirements.txt
RUN pip3 install --no-cache-dir -r requirements.txt

COPY ./solution .

ENV SERVER_PORT=8080

# CMD ["sh", "-c", "exec python3 -m flask run --host=0.0.0.0 --port=$SERVER_PORT"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $SERVER_PORT"]