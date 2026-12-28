# The live site. Run the pipeline first: the image gets the research store it
# made and nothing else, so no source data, private store or key leaves the machine.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src src
COPY output/research.duckdb output/research.duckdb
RUN useradd --no-create-home app
USER app
ENV PORT=8000
CMD ["sh", "-c", "exec python -m src.api --host 0.0.0.0 --port $PORT --separate-visitors"]
