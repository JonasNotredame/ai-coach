package io.aicoach.health

import android.content.Context
import android.os.RemoteException
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import org.json.JSONException

class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        return try {
            Bridge(applicationContext).sync()
            Result.success()
        } catch (error: BridgeFailure) {
            status(error.message ?: "Sync failed.")
            if (error.retryable && runAttemptCount < 5) Result.retry() else Result.failure()
        } catch (_error: SecurityException) {
            status("Health Connect permission was denied or revoked. Open the app to review permissions.")
            Result.failure()
        } catch (_error: RemoteException) {
            status("Health Connect service unavailable.")
            if (runAttemptCount < 5) Result.retry() else Result.failure()
        } catch (_error: JSONException) {
            status("Unexpected server response; open the app to check pairing.")
            Result.failure()
        } catch (_error: IllegalArgumentException) {
            status("Invalid connection or Health Connect data; open the app to review setup.")
            Result.failure()
        } catch (_error: IllegalStateException) {
            status("Health Connect could not complete the read.")
            Result.failure()
        }
    }

    private fun status(message: String) {
        applicationContext.getSharedPreferences("connection", Context.MODE_PRIVATE)
            .edit().putString("last_status", message).apply()
    }
}
