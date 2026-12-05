# Timestral ClickHouse UDF

Make `timestral_function.xml` available through ClickHouse's
`user_defined_executable_functions_config` setting and set `user_scripts_path` to this
directory. The script uses the Timestral venv in its shebang; it must remain executable.
Restart ClickHouse after changing its config.

```bash
./.bin/clickhouse server --daemon \
  --pid-file=/home/ubuntu/repos/breakout-radar/.chdata/clickhouse.pid \
  -- \
  --path=/home/ubuntu/repos/breakout-radar/.chdata/ \
  --http_port=8123 \
  --tcp_port=9000 \
  --user_defined_executable_functions_config=/home/ubuntu/repos/breakout-radar/radar/udf/timestral_function.xml \
  --user_scripts_path=/home/ubuntu/repos/breakout-radar/radar/udf/
```

Call it with the model suffix, for example:

```sql
SELECT timestral_forecast(series, 28, 'Timestral-209M')
FROM radar.downloads_daily
```

Each returned step contains `[q01, q05, q10, q50, q90, q95, q99]`. Models are loaded
on demand and cached in each pool process.
