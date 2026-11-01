package io.aicoach.health

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.health.connect.client.records.metadata.DataOrigin
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime
import kotlin.reflect.KClass

class BridgeFailure(message: String, val retryable: Boolean = false) : Exception(message)

class Bridge(private val context: Context) {
    private val prefs = context.getSharedPreferences("connection", Context.MODE_PRIVATE)

    private fun request(path: String, payload: JSONObject, token: String? = null, endpointOverride: String? = null): JSONObject {
        val endpoint = Settings.endpoint(endpointOverride ?: prefs.getString("endpoint", "") ?: "")
        val bytes = payload.toString().toByteArray(Charsets.UTF_8)
        if (bytes.size > 6 * 1024 * 1024) throw BridgeFailure("Export exceeds 6 MiB; no partial data was sent.")
        val connection = URL("$endpoint/$path").openConnection() as HttpURLConnection
        try {
            connection.requestMethod = "POST"
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 30_000
            connection.readTimeout = 30_000
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            if (token != null) connection.setRequestProperty("Authorization", "Bearer $token")
            connection.setFixedLengthStreamingMode(bytes.size)
            connection.outputStream.use { it.write(bytes) }
            val code = connection.responseCode
            if (code != 200) {
                throw BridgeFailure("Server rejected the request (HTTP $code). Check pairing, source and timezone.",
                    code >= 500 || code == 429)
            }
            val response = connection.inputStream.use { input ->
                val buffer = ByteArray(65537)
                var size = 0
                while (size < buffer.size) {
                    val count = input.read(buffer, size, buffer.size - size)
                    if (count < 0) break
                    size += count
                }
                if (size > 65536) throw BridgeFailure("Oversized server response.")
                String(buffer, 0, size, Charsets.UTF_8)
            }
            return JSONObject(response)
        } catch (_error: IOException) {
            throw BridgeFailure("Connection failed. Check Tailscale, Mac/server availability and HTTPS.", true)
        } finally {
            connection.disconnect()
        }
    }

    fun pair(endpoint: String, code: String) {
        val base = Settings.endpoint(endpoint)
        val normalized = Settings.pairingCode(code)
        val result = request("pair", JSONObject().put("code", normalized), endpointOverride = base)
        val token = result.getString("token")
        val source = result.getString("source_package")
        if (token.length !in 20..200 || !source.matches(Regex("[A-Za-z0-9_.]{1,200}"))) {
            throw BridgeFailure("Invalid server pairing response; no credential saved.")
        }
        prefs.edit().putString("endpoint", base).putString("token", token).putString("source", source).apply()
    }

    private suspend fun <T : Record> records(
        client: HealthConnectClient, type: KClass<T>, start: Instant, end: Instant, source: String,
        encode: (T) -> JSONObject,
    ): JSONArray {
        val result = JSONArray()
        var page: String? = null
        val seenPages = mutableSetOf<String>()
        do {
            val response = client.readRecords(ReadRecordsRequest(
                recordType = type, timeRangeFilter = TimeRangeFilter.between(start, end),
                dataOriginFilter = setOf(DataOrigin(source)), pageSize = 500, pageToken = page,
            ))
            response.records.forEach { row ->
                if (row.metadata.dataOrigin.packageName != source) {
                    throw BridgeFailure("Unexpected Health Connect source; nothing uploaded.")
                }
                result.put(encode(row))
                if (result.length() > 5000) throw BridgeFailure("Too many records; no truncated snapshot uploaded.")
            }
            page = response.pageToken
            if (page != null && !seenPages.add(page!!)) throw BridgeFailure("Repeated Health Connect page; export stopped.")
        } while (page != null)
        return result
    }

    private fun base(row: Record) = JSONObject()
        .put("id", row.metadata.id).put("modified_at", row.metadata.lastModifiedTime.toString())

    suspend fun sync(): String {
        val connection = prefs.all
        val token = connection["token"] as? String ?: throw BridgeFailure("Pair the phone first.")
        val source = connection["source"] as? String ?: throw BridgeFailure("Pair the phone first.")
        val endpoint = connection["endpoint"] as? String ?: throw BridgeFailure("Pair the phone first.")
        if (HealthConnectClient.getSdkStatus(context) != HealthConnectClient.SDK_AVAILABLE) {
            throw BridgeFailure("Health Connect is unavailable; install or update it.")
        }
        val client = HealthConnectClient.getOrCreate(context)
        val granted = client.permissionController.getGrantedPermissions()
        val zone = ZoneId.systemDefault()
        val end = Instant.now()
        val start = ZonedDateTime.now(zone).minusDays(6).toLocalDate().atStartOfDay(zone).toInstant()
        val datasets = JSONObject()
        suspend fun <T : Record> dataset(name: String, type: KClass<T>, encode: (T) -> JSONObject) {
            val allowed = HealthPermission.getReadPermission(type) in granted
            datasets.put(name, JSONObject()
                .put("status", if (allowed) "available" else "permission_denied")
                .put("records", if (allowed) records(client, type, start, end, source, encode) else JSONArray()))
        }
        dataset("heart_rate", HeartRateRecord::class) { row ->
            base(row).put("start", row.startTime.toString()).put("end", row.endTime.toString())
                .put("samples", JSONArray().also { points ->
                    row.samples.sortedBy { it.time }.forEach { sample ->
                        points.put(JSONObject().put("time", sample.time.toString()).put("bpm", sample.beatsPerMinute))
                    }
                })
        }
        dataset("sleep", SleepSessionRecord::class) { row ->
            base(row).put("start", row.startTime.toString()).put("end", row.endTime.toString())
                .put("stages", JSONArray().also { stages ->
                    row.stages.sortedBy { it.startTime }.forEach { stage ->
                        stages.put(JSONObject().put("start", stage.startTime.toString())
                            .put("end", stage.endTime.toString()).put("stage", stage.stage))
                    }
                })
        }
        dataset("steps", StepsRecord::class) { row ->
            base(row).put("start", row.startTime.toString()).put("end", row.endTime.toString()).put("count", row.count)
        }
        dataset("resting_heart_rate", RestingHeartRateRecord::class) { row ->
            base(row).put("time", row.time.toString()).put("bpm", row.beatsPerMinute)
        }
        dataset("hrv_rmssd", HeartRateVariabilityRmssdRecord::class) { row ->
            base(row).put("time", row.time.toString()).put("milliseconds", row.heartRateVariabilityMillis)
        }
        val snapshot = JSONObject().put("schema", 1).put("source_package", source).put("timezone", zone.id)
            .put("captured_at", Instant.now().toString()).put("window_start", start.toString())
            .put("window_end", end.toString()).put("datasets", datasets)
        if (!request("snapshot", snapshot, token, endpointOverride = endpoint).optBoolean("accepted", false)) {
            throw BridgeFailure("Server did not confirm receipt.")
        }
        val missing = datasets.keys().asSequence().filter {
            datasets.getJSONObject(it).getString("status") != "available"
        }.toList()
        val counts = datasets.keys().asSequence().joinToString { name ->
            "$name: ${datasets.getJSONObject(name).getJSONArray("records").length()}"
        }
        val message = "Synced at ${ZonedDateTime.now(zone)}.\nRecords: $counts." +
            if (missing.isEmpty()) "" else "\nNot permitted: ${missing.joinToString()}."
        prefs.edit().putString("last_status", message).apply()
        return message
    }
}
