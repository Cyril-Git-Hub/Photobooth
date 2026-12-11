package com.cyril.photobooth.cameraprobe

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.ImageFormat
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.graphics.Rect
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.hardware.camera2.CameraCaptureSession
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.media.MediaMetadataRetriever
import android.view.Gravity
import android.view.ViewGroup
import android.view.View
import android.widget.Switch
import android.content.ClipData
import android.content.ClipboardManager
import android.util.Size
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.camera2.interop.Camera2CameraControl
import androidx.camera.camera2.interop.CaptureRequestOptions
import androidx.camera.camera2.interop.Camera2Interop
import androidx.camera.camera2.interop.ExperimentalCamera2Interop
import androidx.camera.core.Camera
import androidx.camera.core.CameraState
import androidx.camera.core.AspectRatio
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.UseCaseGroup
import androidx.camera.core.ViewPort
import android.util.Rational
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.FocusMeteringResult
import androidx.camera.core.SurfaceOrientedMeteringPointFactory
import com.google.common.util.concurrent.ListenableFuture
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.camera.video.FileOutputOptions
import androidx.camera.video.FallbackStrategy
import androidx.camera.video.Quality
import androidx.camera.video.QualitySelector
import androidx.camera.video.Recorder
import androidx.camera.video.VideoCapture
import androidx.camera.video.VideoRecordEvent
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import java.io.File
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicBoolean
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import android.app.AlertDialog
import android.app.Activity
import android.app.KeyguardManager
import android.hardware.biometrics.BiometricPrompt
import android.hardware.biometrics.BiometricManager
import android.os.CancellationSignal
import android.view.MotionEvent
import android.view.ViewConfiguration
import android.view.WindowManager
import androidx.activity.OnBackPressedCallback
import androidx.core.view.WindowInsetsControllerCompat

class MainActivity : ComponentActivity() {
    private lateinit var adminPanel: AdminPanel
    private lateinit var previewView: PreviewView
    private var localPreview: Preview? = null
    private var zoomBeforeScan: Float? = null
    private lateinit var report: TextView
    private lateinit var photoButton: Button
    private lateinit var videoButton: Button
    private lateinit var previewStreamButton: Button
    private lateinit var previewUrl: TextView
    private lateinit var operationStatus: TextView
    private lateinit var connectionSummary: TextView
    private lateinit var exposureControls: LinearLayout
    private lateinit var exposureSlider: SeekBar
    private lateinit var exposureLabel: TextView
    private lateinit var zoomPanel: ZoomPanel
    private val exposureSelection = ExposureSelection()
    private var exposureApplyPending = false
    private lateinit var applyExposureButton: Button
    private lateinit var antiBandingButton: Button
    private var antiBandingModes = emptySet<Int>()
    private var antiBandingChoice = AntiBanding.AUTO
    private var antiBandingPreference: String? = null
    private var antiBandingPending = false
    private var antiBandingApplied = false
    private var antiBandingDeviceDefault = false
    private var antiBandingRevision = 0L
    private lateinit var sequenceSwitch: Switch
    private lateinit var torchPanel: TorchPanel
    private lateinit var flashPanel: FlashPanel
    private var sequenceSwitchRendering = false
    private var sequenceSupported = false
    private var sequenceEnabled = false
    private var sequencePreference: String? = null
    private var sequenceLocksRequested = false
    @Volatile private var captureSessionVersion = 0L
    @Volatile private var meteringConvergedAt = 0L
    private val photoSequence by lazy { PhotoSequence(
        now = { SystemClock.elapsedRealtime() },
        later = { delay, task -> mainHandler.postDelayed({ task() }, delay) },
        converged = { val age = SystemClock.elapsedRealtime() - meteringConvergedAt
            meteringConvergedAt > 0 && age in 0..500 },
        setLocked = { locked, done -> applySequenceLocks(locked, done) },
        report = { appendReport("\n$it") },
    ) }
    private var exposureMinimum = 0
    private var exposureStep = 0.0
    private lateinit var healthWarning: TextView
    private lateinit var healthDetails: TextView
    private lateinit var healthSummaryDetails: TextView
    private val healthSummary = HealthSummary()
    @Volatile private var healthJson = "{}"
    private var connectionUrls: List<String> = emptyList()
    private lateinit var cueOverlay: TextView
    private var boothMode = false
    private var enterBoothAfterServerStart = false
    private var previewStreamStarting = false
    private var framingActive = false
    private var authPending = false
    private var biometricCancellation: CancellationSignal? = null
    private val restoreCue = Runnable { if (boothMode) showBoothText(if (framingActive) "Regardez l'objectif" else "Photobooth") }
    private val unlockHold = Runnable { requestBoothExit() }
    private val unlockResult = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        authPending = false
        if (result.resultCode == Activity.RESULT_OK && boothMode) setBoothMode(false)
        else if (boothMode) applyBoothSystemUi()
    }

    private fun showBoothText(message: String) {
        if (!::cueOverlay.isInitialized) return
        cueOverlay.text = message
        cueOverlay.textSize = if (message.length <= 1) 76f else if (message == "Photobooth") 34f else 30f
        // Keep the full background fixed: only the text changes between cues.
    }

    private fun displayCue(cue: String) {
        if (!boothMode) return
        mainHandler.removeCallbacks(restoreCue)
        when (cue) {
            "idle" -> { framingActive = false; showBoothText("Photobooth") }
            "look" -> { framingActive = true; showBoothText("Regardez l'objectif") }
            "processing" -> {
                framingActive = false
                showBoothText("Développement en cours…")
                // The PC clears this when the result is ready; avoid a stuck message after a lost connection.
                mainHandler.postDelayed(restoreCue, 60_000L)
            }
            else -> {
                val message = when (cue) {
                    "capture", "1" -> "Souriez !"
                    "video" -> "\u25cf  Vid\u00e9o en cours"
                    else -> cue
                }
                showBoothText(message)
                mainHandler.postDelayed(restoreCue, if (cue == "video") 22_000L else 3000L)
            }
        }
    }

    private fun applyBoothSystemUi() {
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        if (boothMode) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            controller.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            if (previewServer.isRunning) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            controller.show(WindowInsetsCompat.Type.systemBars())
        }
    }

    private fun setBoothMode(enabled: Boolean) {
        boothMode = enabled
        cameraPreferences.edit().putBoolean("booth_mode", enabled).apply()
        mainHandler.removeCallbacks(restoreCue)
        mainHandler.removeCallbacks(unlockHold)
        framingActive = false
        cueOverlay.visibility = if (enabled) View.VISIBLE else View.GONE
        if (enabled) {
            adminPanel.stopScanning()
            cueOverlay.bringToFront()
            showBoothText("Photobooth")
        }
        applyBoothSystemUi()
    }

    private fun requestBoothExit() {
        if (!boothMode || authPending) return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val cancellation = CancellationSignal()
            biometricCancellation = cancellation
            val prompt = BiometricPrompt.Builder(this)
                .setTitle("Quitter le mode photobooth")
                .setSubtitle("Confirmez votre identit\u00e9 avec le verrouillage du t\u00e9l\u00e9phone")
                .setAllowedAuthenticators(
                    BiometricManager.Authenticators.BIOMETRIC_STRONG or
                        BiometricManager.Authenticators.DEVICE_CREDENTIAL,
                )
                .build()
            authPending = true
            try {
                prompt.authenticate(cancellation, ContextCompat.getMainExecutor(this),
                    object : BiometricPrompt.AuthenticationCallback() {
                        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                            authPending = false
                            biometricCancellation = null
                            if (boothMode) setBoothMode(false)
                        }

                        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                            authPending = false
                            biometricCancellation = null
                            if (boothMode) applyBoothSystemUi()
                        }
                    })
            } catch (error: Exception) {
                authPending = false
                biometricCancellation = null
                android.widget.Toast.makeText(this, "Authentification Android indisponible.", android.widget.Toast.LENGTH_LONG).show()
                applyBoothSystemUi()
            }
            return
        }
        val keyguard = getSystemService(KEYGUARD_SERVICE) as KeyguardManager
        @Suppress("DEPRECATION")
        val intent = keyguard.createConfirmDeviceCredentialIntent("Quitter le mode photobooth", "Confirmez le verrouillage du t\u00e9l\u00e9phone")
        if (intent == null) {
            android.widget.Toast.makeText(this, "Configurez d'abord un verrouillage sur le t\u00e9l\u00e9phone.", android.widget.Toast.LENGTH_LONG).show()
            return
        }
        authPending = true
        unlockResult.launch(intent)
    }

    private var cameraProvider: ProcessCameraProvider? = null
    private var camera: Camera? = null
    private var imageCapture: ImageCapture? = null
    private var videoCapture: VideoCapture<Recorder>? = null
    private var cameraCapabilitiesReported = false
    private var imageAnalysis: ImageAnalysis? = null
    private var recording: androidx.camera.video.Recording? = null
    private var cameraProfileApplying = false
    private var tripleUseCaseBound = false
    private var previewStreamAvailable = false
    private val analysisExecutor = Executors.newSingleThreadExecutor()
    private val previewFrameStore = PreviewFrameStore()
    private val cameraPreferences by lazy { getSharedPreferences("camera_connection", MODE_PRIVATE) }
    private val recoveryStore by lazy { RemoteMediaDirectory.get(filesDir) }
    private val previewServer by lazy { MjpegPreviewServer(
        frameStore = previewFrameStore,
        requestPhoto = { complete -> runOnUiThread { takePhoto(complete) } },
        requestVideoStart = { orientation, complete -> runOnUiThread { startRemoteVideo(orientation, complete) } },
        requestVideoStop = { complete -> runOnUiThread { stopRemoteVideo(complete) } },
        requestCameraSettings = { operation, value, complete ->
            runOnUiThread { controlCamera(operation, value, complete) }
        },
        initialToken = savedAccessToken(),
        requestDeviceHealth = { healthJson },
        showCue = { cue -> runOnUiThread { displayCue(cue) } },
        requestSequencePhoto = { id, last, complete ->
            runOnUiThread { takePhoto(complete, id, last) }
        },
        endPhotoSequence = { id -> runOnUiThread { photoSequence.end(id) } },
        recoveryStore = recoveryStore,
    ) }

    private fun savedAccessToken(): String {
        val saved = cameraPreferences.getString("access_token", null)
        if (saved != null && saved.matches(Regex("[a-f0-9]{32}"))) return saved
        val token = UUID.randomUUID().toString().replace("-", "")
        cameraPreferences.edit().putString("access_token", token).apply()
        return token
    }
    private val lastEncodedFrameAt = AtomicLong(0L)
    private val photoCaptureInProgress = AtomicBoolean(false)
    private var remoteVideoStartCompletion: ((Result<Unit>) -> Unit)? = null
    private var remoteVideoStopCompletion: ((Result<File>) -> Unit)? = null
    private var remoteVideoFile: File? = null
    private var completedRemoteVideo: File? = null
    private var remoteVideoTimeout: Runnable? = null
    private var remoteVideoOrientation: String? = null
    private val videoSessionRebinder = VideoSessionRebinder(
        bind = { orientation -> bindCameraUseCases(orientation) },
        onRestoreFailure = { error ->
            appendReport("\nRestauration cam\u00e9ra impossible : ${error.message}")
            operationStatus.text = "Cam\u00e9ra indisponible \u2014 consulter le diagnostic"
            photoButton.isEnabled = false
            videoButton.isEnabled = false
            previewStreamButton.isEnabled = false
        },
    )
    private val mainHandler = Handler(Looper.getMainLooper())
    private val healthTask = object : Runnable {
        override fun run() {
            runCatching { DeviceHealth.sample(this@MainActivity) }.onSuccess {
                healthJson = it.toString()
                healthDetails.text = DeviceHealth.describe(it)
                healthSummary.record(
                    SystemClock.elapsedRealtime(),
                    if (it.isNull("batteryPercent")) null else it.optInt("batteryPercent"),
                    if (it.isNull("batteryTemperatureC")) null else it.optDouble("batteryTemperatureC"),
                    if (it.isNull("thermalStatus")) null else it.optInt("thermalStatus"),
                    if (it.isNull("storageAvailableBytes")) null else it.optLong("storageAvailableBytes"),
                    if (it.isNull("plugged")) null else it.optBoolean("plugged"),
                    if (!previewServer.isRunning || !previewStreamAvailable) null else {
                        val age = previewFrameStore.latest()?.let { frame -> System.currentTimeMillis() - frame.capturedAtEpochMs }
                        age != null && age in 0L..3000L
                    },
                )
                saveHealthSummary()
                healthSummaryDetails.text = describeHealthSummary()
                val warnings = DeviceHealth.warnings(it)
                healthWarning.text = warnings.joinToString("\n")
                healthWarning.visibility = if (warnings.isEmpty()) View.GONE else View.VISIBLE
            }.onFailure {
                healthDetails.text = "Les informations d'énergie et de stockage ne sont pas disponibles sur cet appareil."
            }
            connectionSummary.text = when {
                !previewServer.isRunning -> "Caméra non connectée · démarre la connexion ou active le mode photobooth."
                previewServer.previewClientCount > 0 -> "Aperçu reçu par un client · ${previewServer.previewClientCount} connexion(s). L'Admin possède son propre appairage."
                else -> "Caméra disponible · le PC ne consulte pas l'aperçu actuellement (normal à l'accueil)."
            }
            mainHandler.postDelayed(this, 10000)
        }
    }

    private fun bootCount(): Int = android.provider.Settings.Global.getInt(
        contentResolver, android.provider.Settings.Global.BOOT_COUNT, -1,
    )

    private fun saveHealthSummary() {
        val state = healthSummary.snapshot()
        val value = JSONObject().apply {
            put("boot", bootCount())
            put("samples", state.samples)
            put("started", state.startedAtMs ?: JSONObject.NULL)
            put("last", state.lastAtMs ?: JSONObject.NULL)
            put("previousDuration", state.previousDurationMs)
            put("minBattery", state.minBattery ?: JSONObject.NULL)
            put("maxTemperature", state.maxBatteryTemperature ?: JSONObject.NULL)
            put("maxThermal", state.maxThermalStatus ?: JSONObject.NULL)
            put("minStorage", state.minStorageBytes ?: JSONObject.NULL)
            put("unplugged", state.unpluggedSamples)
            put("previewSamples", state.previewSamples)
            put("previewUnavailable", state.previewUnavailableSamples)
        }
        getSharedPreferences("health_summary", MODE_PRIVATE).edit().putString("summary", value.toString()).apply()
    }

    private fun restoreHealthSummary() {
        val encoded = getSharedPreferences("health_summary", MODE_PRIVATE).getString("summary", null) ?: return
        runCatching {
            val value = JSONObject(encoded)
            val boot = bootCount()
            val state = HealthSummary.Snapshot(
                value.optInt("samples"),
                if (value.isNull("started")) null else value.optLong("started"),
                if (value.isNull("last")) null else value.optLong("last"),
                value.optLong("previousDuration"),
                if (value.isNull("minBattery")) null else value.optInt("minBattery"),
                if (value.isNull("maxTemperature")) null else value.optDouble("maxTemperature"),
                if (value.isNull("maxThermal")) null else value.optInt("maxThermal"),
                if (value.isNull("minStorage")) null else value.optLong("minStorage"),
                value.optInt("unplugged"), value.optInt("previewSamples"), value.optInt("previewUnavailable"),
            )
            healthSummary.restore(state, boot >= 0 && value.optInt("boot", -1) == boot)
        }
    }

    private fun describeHealthSummary(): String {
        val minutes = healthSummary.durationMs() / 60_000
        val battery = healthSummary.minBattery?.let { "$it %" } ?: "indisponible"
        val temp = healthSummary.maxBatteryTemperature?.let { "$it \u00b0C" } ?: "indisponible"
        val thermal = healthSummary.maxThermalStatus?.toString() ?: "indisponible"
        val storage = healthSummary.minStorageBytes?.let { "${it / (1024 * 1024)} Mio" } ?: "indisponible"
        return "P\u00e9riode de suivi (pauses comprises) : $minutes min, ${healthSummary.samples} relev\u00e9s\n" +
            "Batterie minimum : $battery \u00b7 temp\u00e9rature batterie maximum : $temp\n" +
            "\u00c9tat thermique Android maximum : $thermal (0\u20136) \u00b7 stockage minimum : $storage\n" +
            "Relev\u00e9s sur batterie : ${healthSummary.unpluggedSamples}\n" +
            "Aper\u00e7u local sans image r\u00e9cente : ${healthSummary.previewUnavailableSamples}/${healthSummary.previewSamples} relev\u00e9s (serveur actif)"
    }

    private val cameraPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) initializeCamera() else {
            operationStatus.text = "Autorisation caméra nécessaire — autorise-la dans les paramètres Android puis rouvre l'application"
            appendReport("\nAutorisation caméra refusée.")
        }
    }

    private val microphonePermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        val remoteCompletion = remoteVideoStartCompletion
        if (remoteCompletion != null) {
            if (granted) {
                beginVideoRecording(withAudio = true, remote = true)
            } else {
                remoteVideoStartCompletion = null
                remoteCompletion(Result.failure(SecurityException("Microphone permission was denied")))
            }
        } else {
            beginVideoRecording(withAudio = granted)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        restoreHealthSummary()
        buildUi()
        mainHandler.post(healthTask)
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            initializeCamera()
        } else {
            cameraPermission.launch(Manifest.permission.CAMERA)
        }
    }

    private fun buildUi() {
        val tabLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(CameraUi.background)
        }
        val tabBar = LinearLayout(this).apply {
            setPadding(dp(12), dp(6), dp(12), dp(6))
            setBackgroundColor(android.graphics.Color.WHITE)
        }
        val content = android.widget.FrameLayout(this)
        tabLayout.addView(tabBar)
        tabLayout.addView(content, LinearLayout.LayoutParams(-1, 0, 1f))
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(16), dp(20), dp(20))
        }
        val partyScroll = ScrollView(this).apply { addView(root) }
        content.addView(partyScroll)
        root.addView(CameraUi.hero(this, "Photobooth", "Votre caméra déportée"))
        operationStatus = TextView(this).apply {
            text = "Initialisation de la caméra…"
            textSize = 18f
            setPadding(0, dp(12), 0, dp(12))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        root.addView(operationStatus)
        connectionSummary = TextView(this).apply { textSize = 13f }
        root.addView(connectionSummary)
        healthWarning = TextView(this).apply {
            setTextColor(android.graphics.Color.rgb(153, 27, 27))
            setPadding(0, dp(8), 0, dp(8))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            setTag(R.id.camera_ui_styled, true)
            visibility = View.GONE
        }
        root.addView(healthWarning)
        root.addView(TextView(this).apply {
            text = "Les invités utilisent l'écran du photobooth. Garde cette application ouverte : ce téléphone s'occupe des images."
            textSize = 14f
        })
        previewView = PreviewView(this).apply {
            scaleType = PreviewView.ScaleType.FILL_CENTER
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            background = CameraUi.shape(this, android.graphics.Color.rgb(22, 34, 56), false)
            clipToOutline = true
        }
        root.addView(Switch(this).apply {
            text = "Afficher l'aperçu sur ce téléphone"
            isChecked = false
            setOnCheckedChangeListener { _, checked ->
                previewView.alpha = if (checked) 1f else 0f
                previewView.layoutParams = LinearLayout.LayoutParams(-1, if (checked) dp(200) else 1)
            }
        })
        val boothAction = Button(this).apply {
            text = "Activer le mode photobooth"
            contentDescription = "Activer le mode photobooth protégé"
            CameraUi.button(this, primary = true)
            setOnClickListener {
                val keyguard = getSystemService(KEYGUARD_SERVICE) as KeyguardManager
                if (!keyguard.isDeviceSecure) {
                    AlertDialog.Builder(this@MainActivity)
                        .setTitle("Verrouillage requis")
                        .setMessage("Configurez d'abord un sch\u00e9ma, un code ou un mot de passe Android pour prot\u00e9ger la sortie du mode photobooth.")
                        .setPositiveButton("Compris", null).show()
                } else if (previewServer.isRunning) {
                    setBoothMode(true)
                } else if (!previewStreamAvailable) {
                    AlertDialog.Builder(this@MainActivity)
                        .setTitle("Caméra indisponible")
                        .setMessage("Attends que la caméra soit prête, puis réessaie. Consulte Diagnostic si le problème persiste.")
                        .setPositiveButton("Compris", null).show()
                } else {
                    enterBoothAfterServerStart = true
                    if (!previewStreamStarting) togglePreviewStream()
                }
            }
        }
        root.addView(boothAction)
        val prepareAction = Button(this).apply {
            text = "Préparer l’événement dans Admin"
            CameraUi.button(this)
        }
        root.addView(prepareAction)
        // Keep the preview surface bound even when the local image is hidden.
        previewView.alpha = 0f
        root.addView(previewView, LinearLayout.LayoutParams(-1, 1))

        val diagnostics = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(12))
        }
        val diagnosticScroll = ScrollView(this).apply { addView(diagnostics) }
        diagnosticScroll.setBackgroundColor(CameraUi.background)
        content.addView(diagnosticScroll)
        diagnosticScroll.visibility = View.GONE
        adminPanel = AdminPanel(this, onScanFocus = { point ->
            camera?.cameraControl?.startFocusAndMetering(
                FocusMeteringAction.Builder(point).setAutoCancelDuration(3, TimeUnit.SECONDS).build(),
            )
        }, canScan = { localPreview != null && !cameraProfileApplying },
            readCameraProfile = {
                check(!lightingControlsBusy()) { "Attends la fin de la prise ou du réglage caméra." }
                cameraSettingsJson().also { settings ->
                    zoomPanel.draft?.let { settings.put("profileDraftZoom", it) }
                    if (exposureSelection.selected != null && settings.getBoolean("exposureSupported")) {
                        settings.put("profileDraftExposureEv", exposureSelection.value(settings.getInt("exposure"),
                            settings.getInt("exposureMin"), settings.getInt("exposureMax")) * settings.getDouble("exposureStep"))
                    }
                }
            }, applyCameraProfile = { value, done -> applyCameraProfile(value.toString(), done) }) { scanning ->
            localPreview?.setSurfaceProvider(
                if (scanning) adminPanel.scanPreview.surfaceProvider else previewView.surfaceProvider,
            )
            val activeCamera = camera
            if (scanning && zoomBeforeScan == null && recording == null && activeCamera != null) {
                val zoom = activeCamera.cameraInfo.zoomState.value
                if (zoom != null) {
                    zoomBeforeScan = zoom.zoomRatio
                    activeCamera.cameraControl.setZoomRatio(1f.coerceIn(zoom.minZoomRatio, zoom.maxZoomRatio))
                }
                activeCamera.cameraControl.startFocusAndMetering(focusAction())
            } else if (!scanning) {
                zoomBeforeScan?.let { activeCamera?.cameraControl?.setZoomRatio(it) }
                zoomBeforeScan = null
            }
        }
        adminPanel.view.setBackgroundColor(CameraUi.background)
        content.addView(adminPanel.view)
        adminPanel.view.visibility = View.GONE
        val destinations = listOf(Triple("Caméra", partyScroll, R.drawable.ic_camera),
            Triple("Admin", adminPanel.view, R.drawable.ic_tune),
            Triple("Diagnostic", diagnosticScroll, R.drawable.ic_activity))
        val navigation = mutableListOf<Button>()
        for ((title, page, icon) in destinations) {
            val destination = Button(this).apply {
                text = title
                setOnClickListener {
                    CameraUi.hideKeyboard(this@MainActivity)
                    if (page !== adminPanel.view) {
                        adminPanel.stopScanning()
                        adminPanel.pauseMedia()
                    }
                    // Keep the bound PreviewView surface laid out behind the other pages.
                    partyScroll.alpha = if (page === partyScroll) 1f else 0f
                    partyScroll.importantForAccessibility = if (page === partyScroll) View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
                        else View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
                    diagnosticScroll.visibility = if (page === diagnosticScroll) View.VISIBLE else View.GONE
                    adminPanel.view.visibility = if (page === adminPanel.view) View.VISIBLE else View.GONE
                    navigation.forEachIndexed { index, button ->
                        CameraUi.navigation(button, destinations[index].second === page, destinations[index].third)
                    }
                }
            }
            CameraUi.navigation(destination, page === partyScroll, icon)
            navigation.add(destination)
            tabBar.addView(destination, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
        prepareAction.setOnClickListener { navigation[1].performClick() }
        adminPanel.onBoothRequested = {
            navigation[0].performClick()
            boothAction.performClick()
        }
        diagnostics.addView(CameraUi.hero(this, "Diagnostic", "État et outils de la caméra"))
        healthDetails = TextView(this).apply { textSize = 14f; text = "Lecture de l'état de l'appareil…" }
        diagnostics.addView(healthDetails)
        healthSummaryDetails = TextView(this).apply { textSize = 14f }
        diagnostics.addView(healthSummaryDetails)
        diagnostics.addView(Button(this).apply {
            text = "R\u00e9initialiser le suivi d'endurance"
            setOnClickListener {
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("R\u00e9initialiser le suivi ?")
                    .setMessage("Les mesures cumul\u00e9es seront effac\u00e9es ; le suivi repartira au prochain relev\u00e9.")
                    .setNegativeButton("Annuler", null)
                    .setPositiveButton("R\u00e9initialiser") { _, _ ->
                        healthSummary.restore(HealthSummary().snapshot())
                        getSharedPreferences("health_summary", MODE_PRIVATE).edit().clear().apply()
                        healthSummaryDetails.text = describeHealthSummary()
                    }.show()
            }
        })
        diagnostics.addView(Button(this).apply {
            text = "Copier le diagnostic"
            setOnClickListener {
                val summary = healthDetails.text.toString() + "\n\n" + healthSummaryDetails.text.toString() + "\n\n" + report.text.toString()
                (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager)
                    .setPrimaryClip(ClipData.newPlainText("Diagnostic Photobooth", summary))
                android.widget.Toast.makeText(this@MainActivity, "Diagnostic copié", android.widget.Toast.LENGTH_SHORT).show()
            }
        })
        diagnostics.addView(TextView(this).apply {
            text = "Outils locaux de diagnostic — les invités utilisent le PC."
            textSize = 16f
        })

        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        photoButton = Button(this).apply {
            text = "Photo"
            isEnabled = false
            setOnClickListener { takePhoto() }
        }
        videoButton = Button(this).apply {
            text = "Démarrer vidéo"
            isEnabled = false
            setOnClickListener { toggleVideo() }
        }
        controls.addView(photoButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        controls.addView(videoButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        diagnostics.addView(controls)

        previewStreamButton = Button(this).apply {
            text = "Démarrer la connexion au PC"
            isEnabled = false
            setOnClickListener { togglePreviewStream() }
        }
        CameraUi.button(previewStreamButton)
        root.addView(previewStreamButton, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT,
        ))

        previewUrl = TextView(this).apply {
            textSize = 12f
            setTextIsSelectable(true)
            text = "Aperçu réseau arrêté."
        }
        val connectionDetails = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }
        root.addView(Button(this).apply {
            text = "Adresse et connexion"
            setOnClickListener {
                connectionDetails.visibility = if (connectionDetails.visibility == View.VISIBLE) View.GONE else View.VISIBLE
            }
        })
        root.addView(connectionDetails)
        connectionDetails.addView(previewUrl)
        connectionDetails.addView(Button(this).apply {
            text = "Copier l'adresse de connexion"
            setOnClickListener {
                val url = connectionUrls.firstOrNull()
                if (previewServer.isRunning && url != null) {
                    (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager)
                        .setPrimaryClip(ClipData.newPlainText("Caméra Photobooth", url))
                    android.widget.Toast.makeText(this@MainActivity, "Adresse copiée", android.widget.Toast.LENGTH_SHORT).show()
                } else {
                    android.widget.Toast.makeText(this@MainActivity, "Démarre d'abord la connexion au PC", android.widget.Toast.LENGTH_SHORT).show()
                }
            }
        })

        exposureControls = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = View.GONE
        }
        root.addView(Button(this).apply {
            text = "Réglages de l'objectif"
            setOnClickListener {
                exposureControls.visibility = if (exposureControls.visibility == View.VISIBLE) View.GONE else View.VISIBLE
                if (exposureControls.visibility == View.VISIBLE) refreshExposureControls()
            }
        })
        root.addView(exposureControls)
        zoomPanel = ZoomPanel(this, {
            camera?.cameraInfo?.zoomState?.value?.let {
                LensZoom(it.minZoomRatio.toDouble(), it.maxZoomRatio.toDouble(), it.zoomRatio.toDouble())
            }
        }, { lightingControlsBusy() }, { value, done ->
            controlCamera("zoom", value.toString()) { done(it.isSuccess) }
        })
        exposureControls.addView(zoomPanel.view)
        exposureLabel = TextView(this).apply { text = "Exposition : indisponible" }
        exposureControls.addView(exposureLabel)
        exposureSlider = SeekBar(this).apply {
            contentDescription = "Compensation d'exposition"
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(bar: SeekBar?, progress: Int, fromUser: Boolean) {
                    if (fromUser) exposureSelection.select(exposureMinimum + progress)
                    showExposureValue(exposureMinimum + progress)
                }
                override fun onStartTrackingTouch(bar: SeekBar?) = Unit
                override fun onStopTrackingTouch(bar: SeekBar?) = Unit
            })
        }
        exposureControls.addView(exposureSlider)
        applyExposureButton = Button(this).apply {
            text = "Appliquer l'exposition"
            setOnClickListener {
                if (lightingControlsBusy()) {
                    android.widget.Toast.makeText(this@MainActivity, "Attends la fin de la prise ou du réglage caméra.",
                        android.widget.Toast.LENGTH_LONG).show()
                    return@setOnClickListener
                }
                exposureApplyPending = true
                isEnabled = false
                exposureSlider.isEnabled = false
                val value = exposureMinimum + exposureSlider.progress
                controlCamera("exposure", value.toString()) { result ->
                    exposureApplyPending = false
                    if (result.isSuccess) exposureSelection.confirmed(value)
                    isEnabled = true
                    val message = if (result.isSuccess) "Exposition enregistrée." else
                        "Exposition indisponible. Attends la fin de la prise puis réessaie."
                    android.widget.Toast.makeText(this@MainActivity, message, android.widget.Toast.LENGTH_LONG).show()
                    refreshExposureControls()
                }
            }
        }
        exposureControls.addView(applyExposureButton)
        exposureControls.addView(TextView(this).apply {
            text = "Les curseurs préparent le zoom et l'exposition. Appliquer change la caméra ; Associer la caméra à un profil conserve aussi les sélections non appliquées."
        })
        antiBandingButton = Button(this).apply {
            text = "Anti-scintillement : caméra indisponible"
            isEnabled = false
            setOnClickListener { chooseAntiBanding() }
        }
        exposureControls.addView(antiBandingButton)
        torchPanel = TorchPanel(this,
            blockedReason = { turningOn ->
                when {
                    lightingControlsBusy() -> "Attends la fin de la prise ou de la séquence avant de changer la torche."
                    ::flashPanel.isInitialized && !PhotoFlash.torchChangeAllowed(flashPanel.mode, turningOn) ->
                        "Désactive le flash photo avant d'allumer la torche."
                    else -> null
                }
            },
            report = { appendReport("\n$it") },
        )
        exposureControls.addView(torchPanel.view)
        flashPanel = FlashPanel(this, cameraPreferences,
            blockedReason = { value ->
                when {
                    lightingControlsBusy() -> "Attends la fin de la prise ou de la séquence avant de changer le flash."
                    value != PhotoFlash.OFF && torchPanel.illuminatingOrPending ->
                        "Éteins la torche avant d'activer le flash photo."
                    else -> null
                }
            },
            changed = { refreshSequenceControls() },
        )
        exposureControls.addView(flashPanel.view)
        sequenceSwitch = Switch(this).apply {
            text = "Stabiliser couleurs et luminosité du photomaton/GIF"
            isEnabled = false
            setOnCheckedChangeListener { _, checked ->
                if (sequenceSwitchRendering || checked == sequenceEnabled) return@setOnCheckedChangeListener
                if (cameraProfileApplying || !sequenceSupported || photoSequence.activeId != null || photoCaptureInProgress.get() ||
                    recording != null || remoteVideoStartCompletion != null) {
                    isChecked = sequenceEnabled
                    android.widget.Toast.makeText(this@MainActivity,
                        "Attends la fin de la séquence avant de changer ce réglage.",
                        android.widget.Toast.LENGTH_LONG).show()
                } else {
                    sequenceEnabled = checked
                    sequencePreference?.let { cameraPreferences.edit().putBoolean(it, checked).apply() }
                }
            }
        }
        exposureControls.addView(sequenceSwitch)
        exposureControls.addView(TextView(this).apply {
            text = "Option facultative, désactivée par défaut. Les réglages s'adaptent avant la première pose, puis restent stables jusqu'à la fin de la série. L'automatique reprend pour le prochain invité."
        })
        exposureControls.addView(TextView(this).apply {
            text = "Garde Automatique en général. En cas de bandes sous l'éclairage de la salle, essaie 50 Hz ou 60 Hz si disponible. Le résultat dépend de l'éclairage."
        })
        exposureControls.addView(Button(this).apply {
            text = "Faire la mise au point"
            setOnClickListener {
                isEnabled = false
                controlCamera("focus", null) { result ->
                    isEnabled = true
                    val focused = result.getOrNull()?.let { runCatching { JSONObject(it).optBoolean("focused") }.getOrNull() }
                    val message = when (focused) {
                        true -> "Mise au point confirmée."
                        false -> "Mise au point demandée, netteté non confirmée."
                        null -> "Mise au point indisponible. Réessaie hors prise de vue."
                    }
                    android.widget.Toast.makeText(this@MainActivity, message, android.widget.Toast.LENGTH_LONG).show()
                }
            }
        })
        exposureControls.addView(TextView(this).apply {
            text = "L'exposition est mémorisée sur le téléphone. Le zoom des invités se règle sur l'écran du photobooth."
        })

        diagnostics.addView(Button(this).apply {
            text = "Renouveler l'accès du PC"
            setOnClickListener {
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Renouveler l'accès ?")
                    .setMessage("L'ancienne adresse sera refusée. Il faudra copier la nouvelle adresse dans la configuration du photobooth.")
                    .setNegativeButton("Annuler", null)
                    .setPositiveButton("Renouveler") { _, _ ->
                        if (recording != null || remoteVideoStartCompletion != null || remoteVideoStopCompletion != null) {
                            appendReport("\nAttends la fin de la vidéo avant de renouveler l'accès.")
                        } else {
                            val restart = previewServer.isRunning
                            if (restart) togglePreviewStream()
                            val token = previewServer.renewAccessToken()
                            cameraPreferences.edit().putString("access_token", token).apply()
                            previewUrl.text = "Accès renouvelé. Démarre l'aperçu réseau pour afficher la nouvelle adresse."
                            if (restart) togglePreviewStream()
                        }
                    }.show()
            }
        })

        report = TextView(this).apply {
            textSize = 12f
            setTextIsSelectable(true)
            text = "Initialisation caméra…"
            typeface = android.graphics.Typeface.MONOSPACE
        }
        diagnostics.addView(report)
        CameraUi.polish(tabLayout)
        CameraUi.status(operationStatus, dark = true)
        // Android 15+ can draw the activity behind system bars. Apply the actual
        // insets to the outer container, including changes when folding the Razr.
        ViewCompat.setOnApplyWindowInsetsListener(tabLayout) { view, insets ->
            val safe = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
                    or WindowInsetsCompat.Type.ime(),
            )
            view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            insets
        }
        cueOverlay = TextView(this).apply {
            gravity = Gravity.CENTER
            setTextColor(android.graphics.Color.WHITE)
            setBackgroundColor(android.graphics.Color.rgb(15, 23, 42))
            setPadding(dp(20), dp(20), dp(20), dp(20))
            setTypeface(null, android.graphics.Typeface.BOLD)
            visibility = View.GONE
            var downX = 0f
            var downY = 0f
            val slop = ViewConfiguration.get(this@MainActivity).scaledTouchSlop
            setOnTouchListener { _, event ->
                when (event.actionMasked) {
                    MotionEvent.ACTION_DOWN -> {
                        downX = event.x; downY = event.y
                        mainHandler.removeCallbacks(unlockHold)
                        mainHandler.postDelayed(unlockHold, 3000L)
                    }
                    MotionEvent.ACTION_MOVE -> if (kotlin.math.abs(event.x - downX) > slop || kotlin.math.abs(event.y - downY) > slop) mainHandler.removeCallbacks(unlockHold)
                    MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> mainHandler.removeCallbacks(unlockHold)
                }
                true
            }
        }
        val screen = android.widget.FrameLayout(this)
        screen.addView(tabLayout, android.widget.FrameLayout.LayoutParams(-1, -1))
        screen.addView(cueOverlay, android.widget.FrameLayout.LayoutParams(-1, -1))
        setContentView(screen)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (!boothMode) {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                    isEnabled = true
                }
            }
        })
        if (cameraPreferences.getBoolean("booth_mode", false)) setBoothMode(true)
        ViewCompat.requestApplyInsets(tabLayout)
    }

    private fun initializeCamera() {
        appendReport("\nOuverture CameraX…")
        val providerFuture = ProcessCameraProvider.getInstance(this)
        providerFuture.addListener({
            try {
                cameraProvider = providerFuture.get()
                bindCameraUseCases()
            } catch (error: Exception) {
                operationStatus.text = "Caméra indisponible — consulter le diagnostic"
                appendReport("\nÉchec initialisation CameraX : ${error.message}")
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun bindCameraUseCases(videoOrientation: String? = null) {
        if (videoOrientation == null) {
            bindCameraUseCasesOnce(null, false)
            return
        }
        VideoBindingProfiles.bind(
            bind = { preferFourThree ->
                bindCameraUseCasesOnce(videoOrientation, preferFourThree)
            },
            onFailure = { profile, error ->
                appendReport("\nProfil vidéo $profile indisponible : ${error.message}")
            },
        )
    }

    private fun bindCameraUseCasesOnce(videoOrientation: String?, preferFourThree: Boolean) {
        val provider = cameraProvider ?: error("Camera provider unavailable")
        torchPanel.detach()
        flashPanel.detach()
        zoomPanel.detach()
        exposureSelection.clear()
        exposureApplyPending = false
        photoSequence.reset()
        sequenceLocksRequested = false
        sequenceSupported = false
        meteringConvergedAt = 0L
        val bindingVersion = ++captureSessionVersion
        antiBandingRevision++
        antiBandingPending = false
        antiBandingApplied = false
        antiBandingModes = emptySet()
        antiBandingPreference = null
        refreshAntiBandingControls()
        provider.unbindAll()
        camera = null
        localPreview = null
        imageCapture = null
        videoCapture = null
        imageAnalysis = null
        previewStreamAvailable = false
        previewFrameStore.clear()

        val previewBuilder = Preview.Builder()
        Camera2Interop.Extender(previewBuilder).setSessionCaptureCallback(object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest, result: TotalCaptureResult) {
                if (captureSessionVersion != bindingVersion) return
                val ae = result.get(CaptureResult.CONTROL_AE_STATE)
                val awb = result.get(CaptureResult.CONTROL_AWB_STATE)
                val stable = ae in listOf(CaptureResult.CONTROL_AE_STATE_CONVERGED, CaptureResult.CONTROL_AE_STATE_FLASH_REQUIRED) &&
                    awb == CaptureResult.CONTROL_AWB_STATE_CONVERGED &&
                    result.get(CaptureResult.CONTROL_AE_LOCK) != true && result.get(CaptureResult.CONTROL_AWB_LOCK) != true
                meteringConvergedAt = if (stable) SystemClock.elapsedRealtime() else 0L
            }
        })
        val preview = previewBuilder.build().also {
            it.setSurfaceProvider(previewView.surfaceProvider)
        }
        val still = ImageCapture.Builder()
            .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .build()
        val qualitySelector = QualitySelector.fromOrderedList(
            listOf(Quality.FHD, Quality.HD, Quality.SD),
            FallbackStrategy.lowerQualityOrHigherThan(Quality.SD),
        )
        val recorderBuilder = Recorder.Builder().setQualitySelector(qualitySelector)
        if (preferFourThree) recorderBuilder.setAspectRatio(AspectRatio.RATIO_4_3)
        val recorder = recorderBuilder.build()
        val video = VideoCapture.withOutput(recorder)
        val analysis = ImageAnalysis.Builder()
            // The network preview is only a framing aid. Keep analysis light so
            // the camera can reserve bandwidth for full-resolution stills/video.
            .setTargetResolution(if (preferFourThree) Size(480, 360) else Size(640, 360))
            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
            .setTargetRotation(previewView.display?.rotation ?: android.view.Surface.ROTATION_0)
            .build()
        analysis.setAnalyzer(analysisExecutor) { image -> analyzePreviewFrame(image) }
        val selector = CameraSelector.DEFAULT_BACK_CAMERA

        try {
            camera = if (videoOrientation == null) {
                provider.bindToLifecycle(this, selector, preview, still, video, analysis)
            } else {
                val rotation = previewView.display?.rotation ?: android.view.Surface.ROTATION_0
                val ratio = if (videoOrientation == "portrait") Rational(9, 16) else Rational(16, 9)
                video.targetRotation = rotation
                val groupBuilder = UseCaseGroup.Builder().addUseCase(preview).addUseCase(still).addUseCase(video).addUseCase(analysis)
                val group = groupBuilder.setViewPort(ViewPort.Builder(ratio, rotation).build()).build()
                provider.bindToLifecycle(this, selector, group)
            }
            tripleUseCaseBound = true
            localPreview = preview
            imageCapture = still
            videoCapture = video
            imageAnalysis = analysis
            previewStreamAvailable = true
            appendReport("\nSession active : Preview + ImageCapture + VideoCapture + ImageAnalysis (aperçu réseau 360p).")
            if (videoOrientation != null) {
                val info = video.resolutionInfo
                val analysisInfo = analysis.resolutionInfo
                appendReport("\nCadrage vidéo demandé : $videoOrientation ; profil source=${if (preferFourThree) "4:3" else "compatible"} ; rotation cible=${video.targetRotation} ; " +
                    "vidéo=${info?.resolution ?: "?"}, zone=${info?.cropRect ?: "?"}, rotation=${info?.rotationDegrees ?: "?"}° ; " +
                    "analyse=${analysisInfo?.resolution ?: "?"}, zone=${analysisInfo?.cropRect ?: "?"}.")
            }
        } catch (error: Exception) {
            tripleUseCaseBound = false
            previewStreamAvailable = false
            appendReport("\nÉchec session avec ImageAnalysis : ${error.javaClass.simpleName}: ${error.message}")
            if (videoOrientation != null) throw error
            try {
                provider.unbindAll()
                camera = provider.bindToLifecycle(this, selector, preview, still, video)
                localPreview = preview
                tripleUseCaseBound = true
                imageCapture = still
                videoCapture = video
                imageAnalysis = null
                appendReport("\nRepli actif : Preview + ImageCapture + VideoCapture. Aperçu réseau non disponible.")
            } catch (tripleFallbackError: Exception) {
                appendReport("\nÉchec du repli photo/vidéo : ${tripleFallbackError.message}")
                try {
                    provider.unbindAll()
                    camera = provider.bindToLifecycle(this, selector, preview, still)
                    localPreview = preview
                    imageCapture = still
                    videoCapture = null
                    imageAnalysis = null
                    appendReport("\nRepli actif : Preview + ImageCapture. Vidéo combinée indisponible.")
                } catch (fallbackError: Exception) {
                    appendReport("\nÉchec du repli aperçu + photo : ${fallbackError.message}")
                    throw fallbackError
                }
            }
        }

        photoButton.isEnabled = imageCapture != null
        flashPanel.attach(camera, imageCapture)
        restoreAntiBanding()
        restoreCameraSettings()
        torchPanel.attach(camera)
        videoButton.isEnabled = videoCapture != null
        previewStreamButton.isEnabled = previewStreamAvailable
        operationStatus.text = if (!previewStreamAvailable) "Connexion indisponible sur cette caméra — consulter le diagnostic"
            else if (previewServer.isRunning) "Caméra disponible sur le réseau local"
            else "Caméra prête — démarrer la connexion au PC"
        if (!previewStreamAvailable) {
            previewUrl.text = "Aperçu réseau indisponible sur cette combinaison de flux caméra."
        }
        if (!cameraCapabilitiesReported) {
            appendCameraCapabilities()
            cameraCapabilitiesReported = true
        }
        if (previewStreamAvailable && cameraPreferences.getBoolean("restart_server", false)
            && !previewServer.isRunning) {
            togglePreviewStream()
        }
    }

    private fun focusAction(): FocusMeteringAction {
        val point = SurfaceOrientedMeteringPointFactory(1f, 1f).createPoint(0.5f, 0.5f)
        return FocusMeteringAction.Builder(point, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
            .setAutoCancelDuration(5, TimeUnit.SECONDS).build()
    }

    private fun cameraSettingsJson(): JSONObject {
        val current = camera ?: error("Camera unavailable")
        val zoom = current.cameraInfo.zoomState.value ?: error("Zoom state unavailable")
        val exposure = current.cameraInfo.exposureState
        return JSONObject().put("zoomMin", zoom.minZoomRatio).put("zoomMax", zoom.maxZoomRatio)
            .put("zoom", zoom.zoomRatio).put("exposureSupported", exposure.isExposureCompensationSupported)
            .put("exposureMin", exposure.exposureCompensationRange.lower)
            .put("exposureMax", exposure.exposureCompensationRange.upper)
            .put("exposure", exposure.exposureCompensationIndex)
            .put("exposureStep", exposure.exposureCompensationStep.toDouble())
            .put("focusSupported", current.cameraInfo.isFocusMeteringSupported(focusAction()))
            .put("antiBandingChoices", org.json.JSONArray(AntiBanding.choices(antiBandingModes)))
            .put("antiBanding", antiBandingChoice)
            .put("antiBandingPending", antiBandingPending)
            .put("antiBandingApplied", antiBandingApplied)
            .put("antiBandingDeviceDefault", antiBandingDeviceDefault)
            .put("sequenceConsistencySupported", sequenceSupported)
            .put("sequenceConsistencyEnabled", sequenceEnabled)
            .put("sequenceConsistencyEffective", sequenceEnabled && sequenceSupported && !flashPanel.enabled && !antiBandingPending)
            .put("photoSequenceActive", photoSequence.activeId != null)
            .put("photoSequenceLocked", photoSequence.locked)
            .put("photoSequencePhase", photoSequence.phase)
            .put("torch", torchPanel.snapshot())
            .put("flash", flashPanel.snapshot())
            .put("cameraProfileSupported", true)
            .put("cameraProfileApplying", cameraProfileApplying)
    }

    private fun lightingControlsBusy(): Boolean = cameraProfileApplying || exposureApplyPending || photoCaptureInProgress.get() || photoSequence.activeId != null ||
        recording != null || remoteVideoStartCompletion != null || remoteVideoStopCompletion != null || antiBandingPending

    private fun refreshSequenceControls() {
        if (!::sequenceSwitch.isInitialized) return
        val withFlash = ::flashPanel.isInitialized && flashPanel.enabled
        sequenceSwitchRendering = true
        sequenceSwitch.isChecked = sequenceEnabled && !withFlash
        sequenceSwitch.isEnabled = sequenceSupported && !withFlash
        sequenceSwitch.text = when {
            !sequenceSupported -> "Stabilité photomaton/GIF : non disponible sur cette caméra"
            withFlash -> "Stabilité photomaton/GIF : automatique avec le flash"
            else -> "Stabiliser couleurs et luminosité du photomaton/GIF"
        }
        sequenceSwitchRendering = false
    }

    private fun refreshAntiBandingControls() {
        if (!::antiBandingButton.isInitialized) return
        val available = AntiBanding.choices(antiBandingModes).size > 1
        antiBandingButton.isEnabled = camera != null && available && !antiBandingPending && photoSequence.activeId == null
        antiBandingButton.text = when {
            antiBandingPending -> "Anti-scintillement : application…"
            !available -> "Anti-scintillement : réglage du téléphone"
            !antiBandingApplied -> "Anti-scintillement : non confirmé"
            antiBandingDeviceDefault -> "Anti-scintillement : réglage du téléphone"
            else -> "Anti-scintillement : ${AntiBanding.label(antiBandingChoice, antiBandingModes)}"
        }
    }

    private fun chooseAntiBanding() {
        if (camera == null || antiBandingPending || cameraProfileApplying) return
        val choices = AntiBanding.choices(antiBandingModes)
        AlertDialog.Builder(this).setTitle("Anti-scintillement")
            .setSingleChoiceItems(choices.map { AntiBanding.label(it, antiBandingModes) }.toTypedArray(),
                choices.indexOf(antiBandingChoice)) { dialog, index ->
                dialog.dismiss()
                if (recording != null || remoteVideoStartCompletion != null ||
                    remoteVideoStopCompletion != null || photoCaptureInProgress.get() || photoSequence.activeId != null) {
                    android.widget.Toast.makeText(this, "Attends la fin de la prise avant de changer ce réglage.",
                        android.widget.Toast.LENGTH_LONG).show()
                } else {
                    applyAntiBanding(choices[index], persist = true)
                }
            }.setNegativeButton("Annuler", null).show()
    }

    @OptIn(ExperimentalCamera2Interop::class)
    private fun restoreAntiBanding() {
        val current = camera ?: return
        val info = runCatching { Camera2CameraInfo.from(current.cameraInfo) }.getOrNull()
        antiBandingModes = runCatching {
            info?.getCameraCharacteristic(CameraCharacteristics.CONTROL_AE_AVAILABLE_ANTIBANDING_MODES)
                ?.toSet().orEmpty()
        }.getOrDefault(emptySet())
        antiBandingPreference = info?.let { "anti_banding_${it.cameraId}" }
        sequenceSupported = runCatching {
            info?.getCameraCharacteristic(CameraCharacteristics.CONTROL_AE_LOCK_AVAILABLE) == true &&
                info.getCameraCharacteristic(CameraCharacteristics.CONTROL_AWB_LOCK_AVAILABLE) == true
        }.getOrDefault(false)
        sequencePreference = info?.let { "sequence_consistency_${it.cameraId}" }
        sequenceEnabled = sequenceSupported && sequencePreference?.let { cameraPreferences.getBoolean(it, false) } == true
        refreshSequenceControls()
        antiBandingChoice = AntiBanding.restore(antiBandingPreference?.let {
            cameraPreferences.getString(it, AntiBanding.AUTO)
        }, antiBandingModes)
        applyAntiBanding(antiBandingChoice, persist = false)
    }

    @OptIn(ExperimentalCamera2Interop::class)
    private fun applyAntiBanding(choice: String, persist: Boolean, complete: ((Boolean) -> Unit)? = null) {
        val current = camera ?: run { complete?.invoke(false); return }
        if (antiBandingPending || choice !in AntiBanding.choices(antiBandingModes)) { complete?.invoke(false); return }
        val revision = ++antiBandingRevision
        antiBandingPending = true
        antiBandingApplied = false
        refreshAntiBandingControls()
        val control = runCatching { Camera2CameraControl.from(current.cameraControl) }.getOrNull()
        if (control == null) {
            antiBandingPending = false
            antiBandingChoice = AntiBanding.AUTO
            refreshAntiBandingControls()
            complete?.invoke(false)
            return
        }
        val future = runCatching { control.setCaptureRequestOptions(cameraRequestOptions(choice)) }.getOrElse {
            antiBandingPending = false
            refreshAntiBandingControls()
            appendReport("\nRéglage anti-scintillement indisponible : ${it.message}")
            complete?.invoke(false)
            return
        }
        future.addListener(applied@{
            if (revision != antiBandingRevision || camera !== current) { complete?.invoke(false); return@applied }
            val result = runCatching { future.get() }
            if (result.isSuccess) {
                antiBandingPending = false
                antiBandingApplied = true
                antiBandingChoice = choice
                antiBandingDeviceDefault = AntiBanding.requestMode(choice, antiBandingModes) == null
                if (persist) antiBandingPreference?.let {
                    cameraPreferences.edit().putString(it, choice).apply()
                }
                refreshAntiBandingControls()
                if (persist && complete == null) android.widget.Toast.makeText(this, "Anti-scintillement enregistré.",
                    android.widget.Toast.LENGTH_SHORT).show()
                complete?.invoke(true)
            } else {
                // Optional tuning must never prevent capture. Remove the override
                // and wait for confirmation before announcing device defaults.
                val reset = runCatching { control.clearCaptureRequestOptions() }.getOrElse {
                    antiBandingPending = false
                    refreshAntiBandingControls()
                    appendReport("\nRetour au réglage anti-scintillement du téléphone non confirmé.")
                    complete?.invoke(false)
                    return@applied
                }
                reset.addListener(resetDone@{
                    if (revision != antiBandingRevision || camera !== current) { complete?.invoke(false); return@resetDone }
                    antiBandingPending = false
                    antiBandingApplied = runCatching { reset.get() }.isSuccess
                    antiBandingChoice = AntiBanding.AUTO
                    antiBandingDeviceDefault = true
                    antiBandingPreference?.let { cameraPreferences.edit().remove(it).apply() }
                    refreshAntiBandingControls()
                    appendReport("\nAnti-scintillement non appliqué ; retour au réglage du téléphone " +
                        if (antiBandingApplied) "confirmé." else "non confirmé.")
                    if (persist && complete == null) android.widget.Toast.makeText(this,
                        if (antiBandingApplied) "Réglage non appliqué. Retour au réglage du téléphone." else
                            "Réglage non appliqué. Retour automatique non confirmé, réessaie hors prise.",
                        android.widget.Toast.LENGTH_LONG).show()
                    complete?.invoke(false)
                }, ContextCompat.getMainExecutor(this))
            }
        }, ContextCompat.getMainExecutor(this))
    }

    // All Camera2 overrides are composed here so AE/AWB locks never erase anti-banding.
    private fun cameraRequestOptions(choice: String = antiBandingChoice): CaptureRequestOptions {
        val options = CaptureRequestOptions.Builder()
        AntiBanding.requestMode(choice, antiBandingModes)?.let {
            options.setCaptureRequestOption(CaptureRequest.CONTROL_AE_ANTIBANDING_MODE, it)
        }
        // Outside a locked series leave AE/AWB to CameraX, including its flash
        // pre-capture metering. Replacing the bundle below removes old locks.
        if (sequenceSupported && sequenceLocksRequested) {
            options.setCaptureRequestOption(CaptureRequest.CONTROL_AE_LOCK, true)
            options.setCaptureRequestOption(CaptureRequest.CONTROL_AWB_LOCK, true)
        }
        return options.build()
    }

    private fun applySequenceLocks(locked: Boolean, done: (Boolean) -> Unit) {
        sequenceLocksRequested = locked
        val current = camera
        if (current == null || !sequenceSupported) { done(!locked); return }
        val bindingVersion = captureSessionVersion
        val future = runCatching {
            Camera2CameraControl.from(current.cameraControl).setCaptureRequestOptions(cameraRequestOptions())
        }.getOrElse { done(false); return }
        future.addListener({
            val success = runCatching { future.get() }.isSuccess && captureSessionVersion == bindingVersion
            if (!locked && !success && !sequenceLocksRequested && captureSessionVersion == bindingVersion) {
                appendReport("\nRetour automatique de l'exposition/couleurs non confirmé.")
            }
            done(success)
            refreshAntiBandingControls()
        }, ContextCompat.getMainExecutor(this))
    }

    private fun showExposureValue(index: Int) {
        if (!::exposureLabel.isInitialized) return
        val actual = camera?.cameraInfo?.exposureState?.exposureCompensationIndex ?: index
        exposureLabel.text = "Exposition appliquée : ${String.format(Locale.FRANCE, "%+.2f", actual * exposureStep)} EV" +
            (exposureSelection.selected?.let { " · sélection : ${String.format(Locale.FRANCE, "%+.2f", index * exposureStep)} EV (à appliquer)" } ?: "")
    }

    private fun refreshExposureControls() {
        refreshAntiBandingControls()
        if (::zoomPanel.isInitialized) zoomPanel.refresh()
        if (!::exposureSlider.isInitialized) return
        val state = camera?.cameraInfo?.exposureState
        val supported = state?.isExposureCompensationSupported == true
        exposureSlider.isEnabled = supported && !cameraProfileApplying && !exposureApplyPending
        applyExposureButton.isEnabled = supported && !cameraProfileApplying && !exposureApplyPending
        if (!supported) {
            exposureLabel.text = "Exposition : non disponible sur cette caméra"
            return
        }
        exposureMinimum = state.exposureCompensationRange.lower
        exposureStep = state.exposureCompensationStep.toDouble()
        exposureSlider.max = state.exposureCompensationRange.upper - exposureMinimum
        val selected = exposureSelection.value(state.exposureCompensationIndex, exposureMinimum, state.exposureCompensationRange.upper)
        exposureSlider.progress = selected - exposureMinimum
        showExposureValue(selected)
    }

    private fun applyCameraProfile(value: String?, complete: (Result<String>) -> Unit) {
        var claimed = false
        try {
            val current = camera ?: error("Caméra indisponible.")
            check(!lightingControlsBusy() && current.cameraInfo.cameraState.value?.type == CameraState.Type.OPEN) {
                "Attends que la caméra soit ouverte et la prise terminée."
            }
            val plan = CameraProfileJson.plan(JSONObject(value ?: error("Profil caméra absent.")), cameraSettingsJson())
            cameraProfileApplying = true
            claimed = true
            CameraProfileRunner(plan, { camera === current && !isDestroyed }, { key, setting, done ->
                when (key) {
                    "zoom", "exposure" -> controlCameraInternal(key, setting, true) { done(it.isSuccess) }
                    "antiBanding" -> applyAntiBanding(setting, persist = true, complete = done)
                    "flash" -> done(flashPanel.applySaved(setting))
                    "sequenceConsistency" -> {
                        sequenceEnabled = setting == "true"
                        sequencePreference?.let { cameraPreferences.edit().putBoolean(it, sequenceEnabled).apply() }
                        refreshSequenceControls()
                        done(true)
                    }
                    else -> done(false)
                }
            }, { applied, notices ->
                cameraProfileApplying = false
                exposureSelection.clear()
                zoomPanel.clearDraft()
                refreshExposureControls()
                val result = runCatching {
                    cameraSettingsJson().put("profileResult", JSONObject()
                        .put("applied", org.json.JSONArray(applied)).put("notices", org.json.JSONArray(notices))).toString()
                }
                complete(result)
            }).start()
        } catch (error: Exception) { if (claimed) cameraProfileApplying = false; complete(Result.failure(error)) }
    }

    private fun controlCamera(operation: String, value: String?, complete: (Result<String>) -> Unit) =
        controlCameraInternal(operation, value, false, complete)

    private fun controlCameraInternal(operation: String, value: String?, profileStep: Boolean, complete: (Result<String>) -> Unit) {
        try {
            val current = camera ?: error("Camera unavailable")
            if (operation == "info") {
                complete(Result.success(cameraSettingsJson().toString()))
                return
            }
            if (operation == "profile") { applyCameraProfile(value, complete); return }
            check(!cameraProfileApplying || profileStep) { "Rappel des réglages caméra en cours." }
            check(recording == null && !photoCaptureInProgress.get() && photoSequence.activeId == null) { "Wait until capture is finished" }
            val future: ListenableFuture<*> = when (operation) {
                "zoom" -> {
                    val ratio = value?.toFloatOrNull() ?: error("Invalid zoom")
                    val state = current.cameraInfo.zoomState.value ?: error("Zoom unavailable")
                    require(ratio.isFinite() && ratio in state.minZoomRatio..state.maxZoomRatio) { "Zoom out of range" }
                    current.cameraControl.setZoomRatio(ratio)
                }
                "exposure" -> {
                    val index = value?.toIntOrNull() ?: error("Invalid exposure index")
                    val state = current.cameraInfo.exposureState
                    require(state.isExposureCompensationSupported && state.exposureCompensationRange.contains(index)) {
                        "Exposure compensation unavailable or out of range"
                    }
                    current.cameraControl.setExposureCompensationIndex(index)
                }
                "focus" -> {
                    val action = focusAction()
                    check(current.cameraInfo.isFocusMeteringSupported(action)) { "Focus metering unavailable" }
                    current.cameraControl.startFocusAndMetering(action)
                }
                else -> error("Unknown camera setting")
            }
            future.addListener({
                try {
                    val result = future.get()
                    check(camera === current) { "La caméra a changé pendant le réglage." }
                    if (operation == "zoom") cameraPreferences.edit().putFloat("zoom_ratio", value!!.toFloat()).apply()
                    if (operation == "exposure") cameraPreferences.edit().putInt("exposure_index", value!!.toInt()).apply()
                    val settings = cameraSettingsJson()
                    if (result is FocusMeteringResult) settings.put("focused", result.isFocusSuccessful)
                    complete(Result.success(settings.toString()))
                } catch (error: Exception) { complete(Result.failure(error)) }
            }, ContextCompat.getMainExecutor(this))
        } catch (error: Exception) { complete(Result.failure(error)) }
    }

    private fun restoreCameraSettings() {
        val current = camera ?: return
        current.cameraInfo.zoomState.value?.let { state ->
            val zoom = cameraPreferences.getFloat("zoom_ratio", 1f).coerceIn(state.minZoomRatio, state.maxZoomRatio)
            controlCamera("zoom", zoom.toString()) { result ->
                if (result.isFailure) appendReport("\nZoom mémorisé indisponible : ${result.exceptionOrNull()?.message}")
            }
        }
        val state = current.cameraInfo.exposureState
        if (state.isExposureCompensationSupported) {
            val exposure = cameraPreferences.getInt("exposure_index", 0)
                .coerceIn(state.exposureCompensationRange.lower, state.exposureCompensationRange.upper)
            controlCamera("exposure", exposure.toString()) { result ->
                if (result.isFailure) appendReport("\nExposition mémorisée indisponible : ${result.exceptionOrNull()?.message}")
                if (::exposureControls.isInitialized && exposureControls.visibility == View.VISIBLE) refreshExposureControls()
            }
        }
    }

    private fun togglePreviewStream() {
        if (previewStreamStarting) return
        if (previewServer.isRunning) {
            cameraPreferences.edit().putBoolean("restart_server", false).apply()
            previewServer.stop()
            window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            previewStreamButton.text = "Démarrer la connexion au PC"
            connectionUrls = emptyList()
            operationStatus.text = "Connexion arrêtée"
            previewUrl.text = "Aperçu réseau arrêté."
            appendReport("\nServeur d'aperçu MJPEG arrêté.")
            return
        }

        previewStreamButton.isEnabled = false
        previewStreamStarting = true
        operationStatus.text = "Ouverture de la connexion…"
        previewUrl.text = "Démarrage du serveur MJPEG…"
        previewServer.start(
            onStarted = { urls ->
                runOnUiThread {
                    previewStreamStarting = false
                    cameraPreferences.edit().putBoolean("restart_server", true).apply()
                    window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    previewStreamButton.text = "Arrêter la connexion au PC"
                    connectionUrls = urls
                    operationStatus.text = "Caméra disponible sur le réseau local"
                    previewStreamButton.isEnabled = true
                    val urlText = urls.joinToString("\n").ifBlank { "Aucune adresse IPv4 locale détectée." }
                    previewUrl.text = "Depuis le PC, ouvrir :\n$urlText"
                    appendReport("\nServeur d'aperçu MJPEG actif sur le port 8765.")
                    if (enterBoothAfterServerStart) {
                        enterBoothAfterServerStart = false
                        setBoothMode(true)
                    }
                }
            },
            onError = { message ->
                runOnUiThread {
                    previewStreamStarting = false
                    val showBoothError = enterBoothAfterServerStart
                    enterBoothAfterServerStart = false
                    previewStreamButton.text = "Démarrer la connexion au PC"
                    connectionUrls = emptyList()
                    operationStatus.text = "Connexion indisponible — consulter le diagnostic"
                    previewStreamButton.isEnabled = previewStreamAvailable
                    previewUrl.text = "Échec serveur MJPEG : $message"
                    appendReport("\nÉchec serveur MJPEG : $message")
                    if (showBoothError && !isFinishing && !isDestroyed) {
                        AlertDialog.Builder(this@MainActivity).setTitle("Connexion impossible")
                            .setMessage("La connexion caméra n'a pas pu démarrer. Consulte Diagnostic, puis réessaie.")
                            .setPositiveButton("Compris", null).show()
                    }
                }
            },
        )
    }

    private fun analyzePreviewFrame(image: ImageProxy) {
        try {
            if (::adminPanel.isInitialized) adminPanel.scan(image)
            if (!previewServer.isRunning) return
            val now = SystemClock.elapsedRealtime()
            val previous = lastEncodedFrameAt.get()
            if (now - previous < 66L || !lastEncodedFrameAt.compareAndSet(previous, now)) return

            val capturedAtEpochMs = System.currentTimeMillis()
            val jpeg = encodePreviewJpeg(image) ?: return
            previewFrameStore.publish(MjpegFrame(jpeg, capturedAtEpochMs))
        } catch (error: Exception) {
            runOnUiThread { appendReport("\nErreur encodage aperçu : ${error.message}") }
        } finally {
            image.close()
        }
    }

    private fun encodePreviewJpeg(image: ImageProxy): ByteArray? {
        val width = image.width
        val height = image.height
        if (width <= 0 || height <= 0 || image.planes.size < 3) return null
        val nv21 = imageToNv21(image)
        val rawJpeg = ByteArrayOutputStream()
        // CameraX fournit le cadrage commun au groupe dans cropRect. Sans lui,
        // l'aperçu réseau montre une zone plus large que la vidéo enregistrée.
        val crop = Rect(image.cropRect)
        if (crop.isEmpty || !crop.intersect(0, 0, width, height)) return null
        if (!android.graphics.YuvImage(nv21, ImageFormat.NV21, width, height, null)
                .compressToJpeg(crop, 55, rawJpeg)
        ) return null

        val rotation = image.imageInfo.rotationDegrees
        if (rotation == 0) return rawJpeg.toByteArray()

        val bitmap = BitmapFactory.decodeByteArray(rawJpeg.toByteArray(), 0, rawJpeg.size()) ?: return null
        val matrix = Matrix().apply { postRotate(rotation.toFloat()) }
        val rotated = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
        val output = ByteArrayOutputStream()
        rotated.compress(Bitmap.CompressFormat.JPEG, 78, output)
        if (rotated !== bitmap) rotated.recycle()
        bitmap.recycle()
        return output.toByteArray()
    }

    private fun imageToNv21(image: ImageProxy): ByteArray {
        val width = image.width
        val height = image.height
        val output = ByteArray(width * height * 3 / 2)
        val planes = image.planes
        var offset = 0

        val y = planes[0]
        val yBuffer = y.buffer.duplicate()
        for (row in 0 until height) {
            val rowStart = row * y.rowStride
            for (column in 0 until width) {
                output[offset++] = yBuffer.get(rowStart + column * y.pixelStride)
            }
        }

        val u = planes[1]
        val v = planes[2]
        val uBuffer = u.buffer.duplicate()
        val vBuffer = v.buffer.duplicate()
        for (row in 0 until height / 2) {
            val uRowStart = row * u.rowStride
            val vRowStart = row * v.rowStride
            for (column in 0 until width / 2) {
                output[offset++] = vBuffer.get(vRowStart + column * v.pixelStride)
                output[offset++] = uBuffer.get(uRowStart + column * u.pixelStride)
            }
        }
        return output
    }

    @OptIn(ExperimentalCamera2Interop::class)
    private fun appendCameraCapabilities() {
        val info = camera?.cameraInfo ?: return
        info.cameraState.observe(this) { state ->
            val error = state.error
            if (error != null) {
                appendReport("\nCameraX état ${state.type}, erreur ${error.code}: ${error.cause?.message}")
            }
        }
        try {
            val camera2 = Camera2CameraInfo.from(info)
            val id = camera2.cameraId
            val map = camera2.getCameraCharacteristic(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
            val jpegSizes = map?.getOutputSizes(ImageFormat.JPEG)
                ?.distinctBy { it.width to it.height }
                ?.sortedByDescending { it.width.toLong() * it.height }
                .orEmpty()
            val highResolutionSizes = map?.getHighResolutionOutputSizes(ImageFormat.JPEG)
                ?.distinctBy { it.width to it.height }
                ?.sortedByDescending { it.width.toLong() * it.height }
                .orEmpty()
            val maxResolutionMap = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                camera2.getCameraCharacteristic(
                    CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION,
                )
            } else null
            val maximumResolutionSizes = maxResolutionMap?.getOutputSizes(ImageFormat.JPEG)
                ?.distinctBy { it.width to it.height }
                ?.sortedByDescending { it.width.toLong() * it.height }
                .orEmpty()
            val selected = imageCapture?.resolutionInfo?.resolution
            val hardwareLevel = camera2.getCameraCharacteristic(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
            val afModes = camera2.getCameraCharacteristic(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES)
            val aeRange = camera2.getCameraCharacteristic(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE)
            val maxZoom = camera2.getCameraCharacteristic(CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM)
            val supportedVideo = try {
                Recorder.getVideoCapabilities(info)
                    .getSupportedQualities(androidx.camera.core.DynamicRange.SDR)
                    .joinToString { it.toString() }
            } catch (error: Exception) {
                "indisponible (${error.message})"
            }

            val sizesText = jpegSizes.take(24).joinToString("\n") { size ->
                "  ${size.width} × ${size.height} (${size.width.toLong() * size.height / 1_000_000.0} MP)"
            }
            val highSizesText = highResolutionSizes.take(12).joinToString("\n") { size ->
                "  ${size.width} × ${size.height} (${size.width.toLong() * size.height / 1_000_000.0} MP)"
            }.ifBlank { "  aucun listé" }
            val maxSizesText = maximumResolutionSizes.take(12).joinToString("\n") { size ->
                "  ${size.width} × ${size.height} (${size.width.toLong() * size.height / 1_000_000.0} MP)"
            }.ifBlank { "  API indisponible ou aucun format listé" }
            appendReport(
                """


                Caméra arrière Camera2 : $id
                Niveau matériel : ${hardwareLevel ?: "inconnu"}
                Résolution sélectionnée par CameraX : ${selected?.let { "${it.width} × ${it.height}" } ?: "indisponible"}
                Tailles JPEG exposées (${jpegSizes.size}) :
$sizesText
                Tailles JPEG haute résolution :
$highSizesText
                Tailles JPEG mode résolution maximale (Android 12+) :
$maxSizesText
                Modes AF : ${afModes?.contentToString() ?: "inconnus"}
                Compensation AE : ${aeRange ?: "inconnue"}
                Zoom numérique max : ${maxZoom ?: "inconnu"}×
                Qualités vidéo CameraX : $supportedVideo
                Session photo/vidéo simultanée : $tripleUseCaseBound
                """.trimIndent(),
            )
        } catch (error: Exception) {
            appendReport("\nLecture des caractéristiques Camera2 impossible : ${error.message}")
        }
    }

    private fun takePhoto(remoteCompletion: ((Result<File>) -> Unit)? = null, sequenceId: String? = null, sequenceLast: Boolean = false) {
        if (cameraProfileApplying) {
            remoteCompletion?.invoke(Result.failure(IllegalStateException("Rappel des réglages caméra en cours.")))
            return
        }
        if (!photoCaptureInProgress.compareAndSet(false, true)) {
            remoteCompletion?.invoke(Result.failure(IllegalStateException("A photo is already being captured")))
            return
        }
        photoSequence.prepare(sequenceId,
            sequenceEnabled && !antiBandingPending && PhotoFlash.sequenceLocksAllowed(flashPanel.mode), sequenceSupported) { allowed ->
            if (allowed) capturePreparedPhoto(remoteCompletion, sequenceId, sequenceLast)
            else {
                photoCaptureInProgress.set(false)
                remoteCompletion?.invoke(Result.failure(IllegalStateException("Photo sequence ended")))
            }
            refreshAntiBandingControls()
        }
    }

    private fun capturePreparedPhoto(remoteCompletion: ((Result<File>) -> Unit)?, sequenceId: String?, sequenceLast: Boolean) {
        val complete: ((Result<File>) -> Unit) = { result ->
            photoSequence.finished(sequenceId, sequenceLast, result.isSuccess)
            remoteCompletion?.invoke(result)
            refreshAntiBandingControls()
        }
        val capture = imageCapture ?: run {
            photoCaptureInProgress.set(false)
            appendReport("\nPhoto impossible : ImageCapture indisponible.")
            complete(Result.failure(IllegalStateException("ImageCapture unavailable")))
            return
        }
        photoButton.isEnabled = false
        val file = try { outputFile("photo", ".jpg", remoteCompletion != null) } catch (error: Exception) {
            photoCaptureInProgress.set(false)
            photoButton.isEnabled = imageCapture != null
            appendReport("\nStockage photo indisponible : ${error.message}")
            complete(Result.failure(error))
            return
        }
        try {
        val options = ImageCapture.OutputFileOptions.Builder(file).build()
        capture.takePicture(options, ContextCompat.getMainExecutor(this),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(result: ImageCapture.OutputFileResults) {
                    photoCaptureInProgress.set(false)
                    photoButton.isEnabled = true
                    appendReport("\nPhoto enregistrée : ${file.name} — ${file.length()} octets")
                    appendReportImageDimensions(file)
                    complete(runCatching { if (remoteCompletion != null) recoveryStore.publish(file) else file })
                }

                override fun onError(error: ImageCaptureException) {
                    photoCaptureInProgress.set(false)
                    photoButton.isEnabled = imageCapture != null
                    appendReport("\nÉchec photo : ${error.message}")
                    if (remoteCompletion != null) file.delete()
                    complete(Result.failure(error))
                }
            },
        )
        } catch (error: Exception) {
            photoCaptureInProgress.set(false)
            photoButton.isEnabled = imageCapture != null
            if (remoteCompletion != null) file.delete()
            appendReport("\nPhoto impossible : ${error.message}")
            complete(Result.failure(error))
        }
    }

    private fun appendReportImageDimensions(file: File) {
        val options = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeFile(file.absolutePath, options)
        appendReport("\nDimensions JPEG reçu : ${options.outWidth} × ${options.outHeight}")
    }

    private fun toggleVideo() {
        if (recording != null) {
            videoButton.isEnabled = false
            videoButton.text = "Finalisation…"
            recording?.stop()
            return
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED
        ) {
            beginVideoRecording(withAudio = true)
        } else {
            microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun startRemoteVideo(orientation: String?, complete: (Result<Unit>) -> Unit) {
        if (cameraProfileApplying) { complete(Result.failure(IllegalStateException("Rappel des réglages caméra en cours."))); return }
        if (recording != null || remoteVideoStartCompletion != null) {
            complete(Result.failure(IllegalStateException("A video is already being recorded")))
            return
        }
        if (videoCapture == null) {
            complete(Result.failure(IllegalStateException("VideoCapture is unavailable")))
            return
        }
        remoteVideoStartCompletion = complete
        remoteVideoOrientation = orientation
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED
        ) {
            beginVideoRecording(withAudio = true, remote = true)
        } else {
            microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun stopRemoteVideo(complete: (Result<File>) -> Unit) {
        completedRemoteVideo?.let { file ->
            complete(Result.success(file))
            return
        }
        remoteVideoStopCompletion?.let { previous ->
            remoteVideoStopCompletion = { result ->
                previous(result)
                complete(result)
            }
            return
        }
        if (recording == null || remoteVideoFile == null) {
            complete(Result.failure(IllegalStateException("No remote video recording is active")))
            return
        }
        remoteVideoTimeout?.let(mainHandler::removeCallbacks)
        remoteVideoTimeout = null
        remoteVideoStopCompletion = complete
        videoButton.isEnabled = false
        videoButton.text = "Finalisation…"
        recording?.stop()
    }

    private fun setVideoViewport(orientation: String) {
        check(!photoCaptureInProgress.get() && !adminPanel.scanning) { "Camera busy" }
        check(videoCapture != null) { "Video capture unavailable" }
        videoSessionRebinder.activate(orientation)
    }

    private fun restoreVideoViewport() {
        videoSessionRebinder.restore()
    }

    private fun beginVideoRecording(withAudio: Boolean, remote: Boolean = false) {
        if (cameraProfileApplying) return
        if (remote && remoteVideoOrientation != null) {
            try { setVideoViewport(remoteVideoOrientation!!) } catch (error: Exception) {
                remoteVideoStartCompletion?.invoke(Result.failure(error))
                remoteVideoStartCompletion = null
                remoteVideoOrientation = null
                return
            }
        }
        val video = videoCapture ?: run {
            appendReport("\nVidéo impossible : use case non lié.")
            remoteVideoStartCompletion?.invoke(Result.failure(IllegalStateException("VideoCapture unavailable")))
            remoteVideoStartCompletion = null
            restoreVideoViewport()
            remoteVideoOrientation = null
            return
        }
        val file = try { outputFile("video", ".mp4", remote) } catch (error: Exception) {
            appendReport("\nStockage vidéo indisponible : ${error.message}")
            remoteVideoStartCompletion?.invoke(Result.failure(error))
            remoteVideoStartCompletion = null
            restoreVideoViewport()
            remoteVideoOrientation = null
            return
        }
        if (remote) {
            completedRemoteVideo?.let(recoveryStore::release)
            completedRemoteVideo = null
        }
        remoteVideoFile = if (remote) file else null
        videoButton.isEnabled = false
        videoButton.text = "Démarrage…"
        try {
            val output = FileOutputOptions.Builder(file).build()
            var pending = video.output.prepareRecording(this, output)
            if (withAudio) pending = pending.withAudioEnabled()
            recording = pending.start(ContextCompat.getMainExecutor(this)) { event ->
            when (event) {
                is VideoRecordEvent.Start -> {
                    if (remote) displayCue("video")
                    remoteVideoStartCompletion?.invoke(Result.success(Unit))
                    remoteVideoStartCompletion = null
                    if (remote) {
                        remoteVideoTimeout = Runnable {
                            if (recording != null && remoteVideoStopCompletion == null) {
                                appendReport("\nArrêt automatique de la vidéo distante après 20 secondes.")
                                recording?.stop()
                            }
                        }.also { mainHandler.postDelayed(it, 20_000L) }
                    }
                    videoButton.text = "Arrêter vidéo"
                    operationStatus.text = "Enregistrement vidéo en cours"
                    videoButton.isEnabled = true
                    appendReport("\nEnregistrement démarré (${if (withAudio) "avec" else "sans"} audio). Capture photo maintenant testable.")
                }
                is VideoRecordEvent.Status -> Unit
                is VideoRecordEvent.Finalize -> {
                    if (remote) displayCue(if (event.hasError()) "idle" else "processing")
                    recording = null
                    if (remote) restoreVideoViewport()
                    remoteVideoOrientation = null
                    videoButton.text = "Démarrer vidéo"
                    operationStatus.text = if (previewServer.isRunning) "Caméra disponible sur le réseau local"
                        else "Caméra prête — connexion arrêtée"
                    videoButton.isEnabled = videoCapture != null
                    if (event.hasError()) {
                        appendReport("\nFinalisation vidéo en erreur (${event.error}) : ${event.cause?.message}")
                        val error = event.cause ?: IllegalStateException("Video finalize error ${event.error}")
                        remoteVideoStartCompletion?.invoke(Result.failure(error))
                        remoteVideoStartCompletion = null
                        remoteVideoStopCompletion?.invoke(Result.failure(error))
                        remoteVideoStopCompletion = null
                        remoteVideoFile?.delete()
                        remoteVideoFile = null
                        remoteVideoTimeout?.let(mainHandler::removeCallbacks)
                        remoteVideoTimeout = null
                    } else {
                        appendReport("\nVidéo finalisée : ${file.name} — ${file.length()} octets")
                        appendVideoMetadata(file)
                        val completion = remoteVideoStopCompletion
                        remoteVideoStopCompletion = null
                        remoteVideoTimeout?.let(mainHandler::removeCallbacks)
                        remoteVideoTimeout = null
                        val result = runCatching { if (remote) recoveryStore.publish(file) else file }
                        completedRemoteVideo = if (remote) result.getOrNull() else completedRemoteVideo
                        remoteVideoFile = null
                        result.exceptionOrNull()?.let { appendReport("\nConservation vidéo impossible : ${it.message}") }
                        completion?.invoke(result)
                    }
                }
                else -> Unit
            }
            }
        } catch (error: Exception) {
            if (remote) restoreVideoViewport()
            remoteVideoOrientation = null
            videoButton.text = "Démarrer vidéo"
            videoButton.isEnabled = videoCapture != null
            remoteVideoStartCompletion?.invoke(Result.failure(error))
            remoteVideoStartCompletion = null
            remoteVideoStopCompletion?.invoke(Result.failure(error))
            remoteVideoStopCompletion = null
            remoteVideoFile?.delete()
            remoteVideoFile = null
            appendReport("\nÉchec immédiat démarrage vidéo : ${error.message}")
        }
    }

    private fun appendVideoMetadata(file: File) {
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(file.absolutePath)
            val width = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)
            val height = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)
            val duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
            val rotation = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)
            val audio = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_AUDIO)
            } else "inconnu (API Android < 30)"
            appendReport("\nMédia vidéo : ${width ?: "?"} × ${height ?: "?"}, rotation=${rotation ?: "?"}°, ${duration ?: "?"} ms, piste audio=$audio")
        } catch (error: Exception) {
            appendReport("\nLecture des métadonnées vidéo impossible : ${error.message}")
        } finally {
            retriever.release()
        }
    }

    private fun outputFile(kind: String, extension: String, remote: Boolean = false): File {
        if (remote) return recoveryStore.begin(extension)
        val directory = File(filesDir, "camera-probe")
        check(directory.exists() || directory.mkdirs()) { "Impossible de créer le dossier média" }
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(Date())
        return File(directory, "$kind-$stamp$extension")
    }

    private fun appendReport(message: String) {
        if (::report.isInitialized) {
            val combined = report.text.toString() + message
            report.text = if (combined.length > 32768) "… journal limité aux dernières entrées …\n" + combined.takeLast(32000) else combined
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    override fun onPause() {
        if (::adminPanel.isInitialized) adminPanel.pauseMedia()
        super.onPause()
    }

    override fun onDestroy() {
        if (::torchPanel.isInitialized) torchPanel.close()
        photoSequence.reset()
        captureSessionVersion++
        mainHandler.removeCallbacksAndMessages(null)
        antiBandingRevision++
        mainHandler.removeCallbacks(healthTask)
        biometricCancellation?.cancel()
        biometricCancellation = null
        mainHandler.removeCallbacks(restoreCue)
        mainHandler.removeCallbacks(unlockHold)
        if (::adminPanel.isInitialized) adminPanel.close()
        previewServer.close()
        completedRemoteVideo?.let(recoveryStore::release)
        recording?.stop()
        cameraProvider?.unbindAll()
        analysisExecutor.shutdown()
        super.onDestroy()
    }
}
