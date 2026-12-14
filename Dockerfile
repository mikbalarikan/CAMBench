FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 \
    NUMBA_NUM_THREADS=1 NUMBA_CACHE_DIR=/tmp/cambench-jit PORT=7860 \
    CAMBENCH_BIND=0.0.0.0
RUN useradd --create-home --uid 1000 bench
WORKDIR /home/bench/app
RUN chown bench:bench /home/bench/app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=bench:bench tools/ /home/bench/app/tools/
COPY --chown=bench:bench space/ /home/bench/app/space/
COPY --chown=bench:bench evaluator/ /home/bench/app/evaluator/
COPY --chown=bench:bench docs/SUBMISSION.md /home/bench/app/docs/
COPY --chown=bench:bench server.py /home/bench/app/
USER bench
RUN python tools/fetch_assets.py
EXPOSE 7860
CMD ["python","server.py"]
