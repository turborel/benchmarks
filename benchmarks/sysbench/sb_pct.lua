-- Per-second p50/p95/p99/max latency for sysbench's --report-interval.
--
-- Stock sysbench reports one percentile per interval. Its reporting thread
-- computes that percentile by draining the interval's histogram into
-- sb_latency_histogram.temp_array, so right after it, in the report hook,
-- temp_array holds exactly this interval's latencies. This reads it through
-- the FFI and prints every percentile the plots need. Values are histogram
-- bucket bounds (1024 log-spaced buckets, about 1.8% wide), as sysbench's own
-- percentiles are. sysbench itself is unchanged.
ffi.cdef[[
typedef struct {
  uint64_t  *cumulative_array;
  uint64_t   cumulative_nevents;
  uint64_t  *temp_array;
  uint64_t **interm_slots;
  size_t     array_size;
  double     range_min;
  double     range_max;
  double     range_deduct;
  double     range_mult;
} sb_pct_histogram_t;
extern sb_pct_histogram_t sb_latency_histogram;
]]

local function interval_percentiles()
   local h = ffi.C.sb_latency_histogram
   local a, n = h.temp_array, tonumber(h.array_size)
   local total, top = 0, -1
   for i = 0, n - 1 do
      local c = tonumber(a[i])
      if c > 0 then total = total + c; top = i end
   end
   local function bound(i) return math.exp(i / h.range_mult + h.range_deduct) end
   if total == 0 then return 0, 0, 0, 0 end
   local want = { math.floor(total * 0.50 + 0.5), math.floor(total * 0.95 + 0.5),
                  math.floor(total * 0.99 + 0.5) }
   local out, k, cur = {}, 1, 0
   for i = 0, n - 1 do
      cur = cur + tonumber(a[i])
      while k <= 3 and cur >= want[k] do out[k] = bound(i); k = k + 1 end
      if k > 3 then break end
   end
   return out[1], out[2], out[3], bound(top)
end

function sysbench.hooks.report_intermediate(stat)
   local s = stat.time_interval
   local p50, p95, p99, pmax = interval_percentiles()
   print(string.format("[ %.0fs ] thds: %u tps: %.2f qps: %.2f (r/w/o: %.2f/%.2f/%.2f) "
                          .. "lat (ms) p50: %.2f p95: %.2f p99: %.2f max: %.2f err/s: %.2f reconn/s: %.2f",
                       stat.time_total, stat.threads_running, stat.events / s,
                       (stat.reads + stat.writes + stat.other) / s,
                       stat.reads / s, stat.writes / s, stat.other / s,
                       p50, p95, p99, pmax, stat.errors / s, stat.reconnects / s))
   io.stdout:flush()
end
