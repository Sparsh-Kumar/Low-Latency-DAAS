# Live Orderbooks Consumer

Consumes orderbook records from the Kafka partition selected by `KAFKA_PARTITION_KEY` and writes batches as Parquet files to an S3 bucket. The consumer uses the Kafka key format produced by the live orderbooks job: `symbol:market_type:exchange_id`.

Set `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC`, `KAFKA_PARTITION_KEY`, and `S3_BUCKET_NAME`. The default MinIO endpoint is `http://localhost:9000`; set `S3_ENDPOINT_URL` when it differs. Credentials come from `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY`, or fall back to `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD`. `KAFKA_CONSUMER_GROUP_ID`, `S3_BATCH_SIZE`, and `S3_FLUSH_INTERVAL_SECONDS` are optional. When running in Docker Compose, use `kafka-broker:9092` and `http://minio:9000` for the endpoints.

Each uploaded file is stored as:

```text
YYYY-MM-DD/Orderbook/<exchange>/<symbol>/raw/<batch-id>.parquet
```

Run from the repository root:

```bash
uv sync --project jobs/live_orderbooks_consumer --locked
uv run --project jobs/live_orderbooks_consumer --locked \
  python -m jobs.live_orderbooks_consumer.consumer.job
```
