package io.aicoach.health

import android.os.Bundle
import android.os.RemoteException
import android.text.InputType
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.lifecycle.lifecycleScope
import androidx.work.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONException
import java.util.concurrent.TimeUnit

const val PRIVACY = "This companion reads only heart rate, sleep, steps, resting heart rate and RMSSD HRV " +
    "from the source chosen on your private coach server. Missing or denied data stays missing. " +
    "Selected measurements travel over your private Tailscale HTTPS connection, not an app cloud. " +
    "The coach may provide relevant measurements to its serving AI, which may be hosted. " +
    "This app never writes Health Connect, uploads workouts, changes routines or writes Intervals wellness. " +
    "No accounts, medical notes, nutrition or location are exported. Phone credentials are private and excluded from backups. " +
    "Revoke permissions in Health Connect or revoke the pairing on your coach server to stop uploads."

class PrivacyActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(TextView(this).apply { text = PRIVACY; setPadding(24, 48, 24, 24) })
    }
}

class MainActivity : ComponentActivity() {
    private lateinit var status: TextView
    private lateinit var automatic: CheckBox
    private val permissions = setOf(
        HealthPermission.getReadPermission(HeartRateRecord::class),
        HealthPermission.getReadPermission(SleepSessionRecord::class),
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(RestingHeartRateRecord::class),
        HealthPermission.getReadPermission(HeartRateVariabilityRmssdRecord::class),
    )
    private val permissionRequest = registerForActivityResult(
        PermissionController.createRequestPermissionResultContract()
    ) {
        execute {
            val schedule = withContext(Dispatchers.Main) { configureAutomatic() }
            Bridge(this@MainActivity).sync() + "\n" + schedule
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("connection", MODE_PRIVATE)
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 40, 24, 24) }
        layout.addView(TextView(this).apply { text = "AI Coach Health"; textSize = 24f })
        layout.addView(TextView(this).apply { text = PRIVACY })
        val endpoint = EditText(this).apply {
            hint = "https://your-server.ts.net/coach-health"
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setText(prefs.getString("endpoint", ""))
        }
        val code = EditText(this).apply {
            hint = "Eight-character private pairing code"
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val consent = CheckBox(this).apply { text = "I agree to the selected data sharing described above." }
        automatic = CheckBox(this).apply {
            text = "Automatic sync every 6 hours (requires background-read permission)"
            isChecked = prefs.getBoolean("automatic", true)
        }
        status = TextView(this).apply { text = prefs.getString("last_status", "Pair, grant read permissions, then sync.") }
        layout.addView(endpoint); layout.addView(code); layout.addView(consent); layout.addView(automatic)
        layout.addView(Button(this).apply {
            text = "Pair phone"
            setOnClickListener {
                if (!consent.isChecked) {
                    status.text = "Review and acknowledge sharing before pairing."
                } else {
                    val address = endpoint.text.toString()
                    val pairing = code.text.toString()
                    execute {
                        Bridge(this@MainActivity).pair(address, pairing)
                        withContext(Dispatchers.Main) { code.text.clear() }
                        "Paired. Grant Health Connect permissions, then sync."
                    }
                }
            }
        })
        layout.addView(Button(this).apply {
            text = "Grant selected read permissions"
            setOnClickListener {
                if (HealthConnectClient.getSdkStatus(this@MainActivity) != HealthConnectClient.SDK_AVAILABLE) {
                    status.text = "Install/update Health Connect and enable Samsung Health sharing first."
                } else {
                    prefs.edit().putBoolean("automatic", automatic.isChecked).apply()
                    val client = HealthConnectClient.getOrCreate(this@MainActivity)
                    val background = if (automatic.isChecked &&
                        client.features.getFeatureStatus(HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_IN_BACKGROUND) ==
                        HealthConnectFeatures.FEATURE_STATUS_AVAILABLE) {
                        setOf(HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND)
                    } else emptySet()
                    permissionRequest.launch(permissions + background)
                }
            }
        })
        layout.addView(Button(this).apply { text = "Sync now"; setOnClickListener { execute { Bridge(this@MainActivity).sync() } } })
        automatic.setOnCheckedChangeListener { _, checked ->
            prefs.edit().putBoolean("automatic", checked).apply()
            execute { withContext(Dispatchers.Main) { configureAutomatic() } }
        }
        layout.addView(status)
        setContentView(ScrollView(this).apply {
            addView(layout)
            setOnApplyWindowInsetsListener { view, insets ->
                view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
                insets
            }
        })
    }

    private suspend fun configureAutomatic(): String {
        val manager = WorkManager.getInstance(this)
        val client = if (HealthConnectClient.getSdkStatus(this) == HealthConnectClient.SDK_AVAILABLE)
            HealthConnectClient.getOrCreate(this) else null
        val allowed = client?.permissionController?.getGrantedPermissions().orEmpty()
        if (!automatic.isChecked || HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND !in allowed) {
            manager.cancelUniqueWork("watch-health")
            return if (automatic.isChecked) "Automatic sync is not active. Grant background-read permission, or use Sync now."
                else "Automatic sync is disabled; use Sync now."
        }
        val request = PeriodicWorkRequestBuilder<SyncWorker>(6, TimeUnit.HOURS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.MINUTES)
            .build()
        manager.enqueueUniquePeriodicWork("watch-health", ExistingPeriodicWorkPolicy.UPDATE, request)
        return "Automatic sync scheduled; Android controls execution timing."
    }

    private fun execute(operation: suspend () -> String) {
        status.text = "Working..."
        lifecycleScope.launch {
            status.text = try {
                withContext(Dispatchers.IO) { operation() }
            } catch (error: BridgeFailure) {
                error.message
            } catch (_error: SecurityException) {
                "Read permission denied. Review Health Connect permissions."
            } catch (_error: RemoteException) {
                "Health Connect service unavailable; retry after it is ready."
            } catch (_error: JSONException) {
                "Unexpected server response; no sync was confirmed."
            } catch (_error: IllegalArgumentException) {
                "Invalid endpoint, pairing code or Health Connect data."
            } catch (_error: IllegalStateException) {
                "Health Connect could not complete the read."
            }
            getSharedPreferences("connection", MODE_PRIVATE).edit()
                .putString("last_status", status.text.toString()).apply()
        }
    }
}
