# InfluxDB

Add an InfluxDB data source with the base URL of an InfluxDB 2.x server, its organization and bucket names, and an API token with permission to write to that bucket. Use HTTPS on an untrusted network.

**Check server health** calls the server's health endpoint. **Write point** writes one measurement with one or more fields and optional string tags. Omit the timestamp to use server time or supply an ISO 8601 timestamp with a time zone. Timestamp precision is microseconds.

To record a sensor from a workflow, use **Write point** and bind a sensor reading to a field such as `temperature`. Supply a measurement such as `greenhouse` and tags such as `{"location":"south"}`. InfluxDB distinguishes integer and decimal fields. Use **Force decimal type for these fields** when a numeric workflow value can be integral and needs to be stored as a decimal.

[InfluxDB Write API](https://docs.influxdata.com/influxdb/v2/api/write/) · [InfluxDB line protocol](https://docs.influxdata.com/influxdb/v2/reference/syntax/line-protocol/)
