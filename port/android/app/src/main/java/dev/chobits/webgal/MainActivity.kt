package dev.chobits.webgal

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.Settings
import android.util.Base64
import android.util.Log
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.ConsoleMessage
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.browser.customtabs.CustomTabsIntent
import androidx.core.graphics.createBitmap
import androidx.core.net.toUri
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewAssetLoader.AssetsPathHandler
import androidx.webkit.WebViewClientCompat
import java.io.BufferedInputStream
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.FilterInputStream
import java.io.InputStream
import java.io.RandomAccessFile
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import kotlin.math.ceil

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var content: FrameLayout

    @Volatile private var activeGameDir: File? = null
    @Volatile private var toolbarInsets = "0,0,0"
    @Volatile private var appInForeground = false
    private var pageLoaded = false

    private var saveLoadPath: ValueCallback<Array<Uri>>? = null
    private var pendingSaveData: String? = null
    private var pendingFolderToApply: File? = null

    private val saveCreateLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            writeSaveFile(result.data)
        }
        pendingSaveData = null
    }

    private val saveOpenLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uris = if (result.resultCode == Activity.RESULT_OK && result.data != null) {
            WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data)
        } else {
            null
        }
        saveLoadPath?.onReceiveValue(uris)
        saveLoadPath = null
    }

    private val folderPickerLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val treeUri = if (result.resultCode == Activity.RESULT_OK) result.data?.data else null
        if (treeUri != null) {
            takeReadPermission(treeUri)
            handleSelectedFolder(treeUri)
        } else if (activeGameDir == null) {
            showMissingResourceDialog()
        }
    }

    private val zipPickerLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val zipUri = if (result.resultCode == Activity.RESULT_OK) result.data?.data else null
        if (zipUri != null) {
            takeReadPermission(zipUri)
            extractZipAndApply(zipUri)
        } else if (activeGameDir == null) {
            showMissingResourceDialog()
        }
    }

    private val storagePermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        val granted = grants.values.any { it }
        if (granted) {
            pendingFolderToApply?.let {
                pendingFolderToApply = null
                applyGameDirectory(it)
            }
        } else {
            Toast.makeText(this, "未授予读取权限，无法访问外部目录", Toast.LENGTH_LONG).show()
            if (activeGameDir == null) showMissingResourceDialog()
        }
    }

    @SuppressLint("JavascriptInterface", "SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        if (BuildConfig.DEBUG) {
            WebView.setWebContentsDebuggingEnabled(true)
        }

        webView = WebView(this)
        content = FrameLayout(this).apply { addView(webView) }
        setContentView(content)
        applyFullscreen()

        ViewCompat.setOnApplyWindowInsetsListener(content) { _, insets ->
            val bars = insets.getInsetsIgnoringVisibility(
                WindowInsetsCompat.Type.navigationBars() or WindowInsetsCompat.Type.displayCutout()
            )
            val gestures = insets.getInsets(WindowInsetsCompat.Type.mandatorySystemGestures())
            val safeLeft = maxOf(bars.left, gestures.left)
            val safeRight = maxOf(bars.right, gestures.right)
            val safeBottom = maxOf(bars.bottom, gestures.bottom)
            val density = resources.displayMetrics.density.coerceAtLeast(1f)
            toolbarInsets = listOf(safeLeft, safeRight, safeBottom)
                .joinToString(",") { ceil(it / density).toInt().toString() }
            webView.evaluateJavascript("window.webgalUpdateToolbarInsets && window.webgalUpdateToolbarInsets()", null)
            insets
        }
        ViewCompat.requestApplyInsets(content)

        webView.settings.apply {
            javaScriptEnabled = true
            mediaPlaybackRequiresUserGesture = false
            domStorageEnabled = true
            databaseEnabled = true
            allowFileAccess = true
            allowContentAccess = true
            useWideViewPort = true
            loadWithOverviewMode = true
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
        }
        webView.overScrollMode = View.OVER_SCROLL_NEVER

        val assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", AssetsPathHandler(this))
            .build()

        webView.webViewClient = object : WebViewClientCompat() {
            override fun shouldInterceptRequest(
                view: WebView,
                request: WebResourceRequest
            ): WebResourceResponse? {
                val url = request.url
                val path = url.path ?: ""
                if (url.host == "appassets.androidplatform.net" && path.startsWith(GAME_PATH_PREFIX)) {
                    val relPath = path.removePrefix(GAME_PATH_PREFIX).trimStart('/')
                    val targetFile = resolveGameSubFile(relPath)
                    if (targetFile != null) {
                        val mimeType = getMimeType(targetFile.name)
                        val rangeHeader = request.requestHeaders.entries
                            .firstOrNull { it.key.equals("Range", ignoreCase = true) }?.value
                        val encoding = if (isTextMime(mimeType)) "UTF-8" else null

                        return if (rangeHeader != null && targetFile.length() > 0) {
                            handleRangeRequest(targetFile, mimeType, rangeHeader)
                        } else {
                            val headers = mutableMapOf(
                                "Access-Control-Allow-Origin" to "*",
                                "Access-Control-Expose-Headers" to "Content-Range, Content-Length, Accept-Ranges",
                                "Accept-Ranges" to "bytes",
                                "Content-Type" to mimeType,
                                "Content-Length" to targetFile.length().toString(),
                                "Cache-Control" to "public, max-age=3600"
                            )
                            WebResourceResponse(mimeType, encoding, 200, "OK", headers, FileInputStream(targetFile))
                        }
                    }
                    Log.w(TAG, "Missing game asset: $relPath (dir=${activeGameDir?.absolutePath})")
                }

                val decoded = Uri.decode(url.toString()).toUri()
                val intercepted = assetLoader.shouldInterceptRequest(decoded)
                intercepted?.let {
                    if (path.endsWith(".js", true) || path.endsWith(".mjs", true)) {
                        it.mimeType = "text/javascript"
                    }
                }
                return intercepted
            }

            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest
            ): Boolean {
                val target = request.url
                if (target.host == "appassets.androidplatform.net") return false
                CustomTabsIntent.Builder().build().launchUrl(this@MainActivity, target)
                return true
            }
        }

        webView.addJavascriptInterface(ExportInterface(), "Export")
        webView.addJavascriptInterface(AndroidBridge(), "AndroidBridge")

        webView.setDownloadListener { url, _, _, _, _ ->
            if (url.startsWith("blob:")) {
                getBlobData(url)
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                view: WebView,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams
            ): Boolean {
                saveLoadPath?.onReceiveValue(null)
                saveLoadPath = filePathCallback
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "application/json"
                }
                saveOpenLauncher.launch(intent)
                return true
            }

            override fun onConsoleMessage(consoleMessage: ConsoleMessage?): Boolean {
                consoleMessage ?: return false
                val text = "${consoleMessage.sourceId()}:${consoleMessage.lineNumber()} ${consoleMessage.message()}"
                when (consoleMessage.messageLevel()) {
                    ConsoleMessage.MessageLevel.ERROR -> Log.e(CONSOLE_TAG, text)
                    ConsoleMessage.MessageLevel.WARNING -> Log.w(CONSOLE_TAG, text)
                    else -> Log.d(CONSOLE_TAG, text)
                }
                return true
            }

            override fun getDefaultVideoPoster(): Bitmap = createBitmap(10, 10)

            override fun onCloseWindow(window: WebView?) {
                super.onCloseWindow(window)
                finish()
            }
        }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                webView.evaluateJavascript(
                    "(() => { const btn = document.querySelector('[class*=\"_readerOverlay_\"] [class*=\"_backBtn_\"]'); if (btn) { btn.click(); return 'closed'; } return 'none'; })()"
                ) { res ->
                    if (res == null || !res.contains("closed")) {
                        showQuickResourceMenu()
                    }
                }
            }
        })

        activeGameDir = resolveActiveGameDir()
        if (activeGameDir != null) {
            Log.i(TAG, "Mounted external game dir: ${activeGameDir?.absolutePath}")
            loadGamePage()
        } else {
            val detectedZip = detectGameZipFile()
            if (detectedZip != null) {
                showFoundZipPrompt(detectedZip)
            } else {
                showMissingResourceDialog()
            }
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) applyFullscreen()
    }

    private fun resolveGameSubFile(relPath: String): File? {
        if (relPath.isEmpty()) return null
        val dir = activeGameDir ?: resolveActiveGameDir() ?: return null
        return try {
            val base = dir.canonicalFile
            val candidate = File(base, relPath).canonicalFile
            if (candidate.path.startsWith(base.path + File.separator) && candidate.isFile) {
                candidate
            } else {
                null
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun loadGamePage(forceReload: Boolean = false) {
        if (pageLoaded && !forceReload) return
        pageLoaded = true
        webView.visibility = View.VISIBLE
        webView.loadUrl(getString(R.string.load_url))
    }

    private class BoundedInputStream(
        file: File,
        startPos: Long,
        length: Long
    ) : InputStream() {
        private val raf = RandomAccessFile(file, "r").apply {
            if (startPos > 0) seek(startPos)
        }
        private var remaining = length

        override fun read(): Int {
            if (remaining <= 0) return -1
            val b = raf.read()
            if (b != -1) remaining--
            return b
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            if (remaining <= 0) return -1
            val toRead = minOf(len.toLong(), remaining).toInt()
            val bytesRead = raf.read(b, off, toRead)
            if (bytesRead > 0) {
                remaining -= bytesRead
            }
            return bytesRead
        }

        override fun available(): Int = minOf(remaining, Int.MAX_VALUE.toLong()).toInt()

        override fun close() {
            try {
                raf.close()
            } catch (_: Exception) {
            }
        }
    }

    private class CountingInputStream(input: InputStream) : FilterInputStream(input) {
        @Volatile var bytesRead: Long = 0L
            private set

        override fun read(): Int {
            val b = super.read()
            if (b != -1) bytesRead++
            return b
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            val n = super.read(b, off, len)
            if (n > 0) bytesRead += n
            return n
        }
    }

    private fun isTextMime(mime: String): Boolean {
        return mime.startsWith("text/") || mime.contains("json") || mime.contains("javascript")
    }

    private fun handleRangeRequest(file: File, mimeType: String, rangeHeader: String): WebResourceResponse {
        val fileLength = file.length()
        var rangeStart = 0L
        var rangeEnd = fileLength - 1L

        val spec = rangeHeader.substringAfter("bytes=", "").trim()
        if (spec.isNotEmpty()) {
            val parts = spec.split("-", limit = 2)
            try {
                if (parts[0].isEmpty() && parts.size > 1 && parts[1].isNotEmpty()) {
                    val suffix = parts[1].toLong()
                    rangeStart = (fileLength - suffix).coerceAtLeast(0L)
                    rangeEnd = fileLength - 1L
                } else if (parts[0].isNotEmpty()) {
                    rangeStart = parts[0].toLong()
                    if (parts.size > 1 && parts[1].isNotEmpty()) {
                        rangeEnd = parts[1].toLong()
                    }
                }
            } catch (_: Exception) {
                rangeStart = 0L
                rangeEnd = fileLength - 1L
            }
        }

        if (rangeStart < 0L || rangeStart >= fileLength || rangeStart > rangeEnd) {
            val errHeaders = mapOf(
                "Access-Control-Allow-Origin" to "*",
                "Accept-Ranges" to "bytes",
                "Content-Range" to "bytes */$fileLength"
            )
            return WebResourceResponse(
                "text/plain",
                "UTF-8",
                416,
                "Range Not Satisfiable",
                errHeaders,
                ByteArrayInputStream(ByteArray(0))
            )
        }

        rangeEnd = minOf(rangeEnd, fileLength - 1L)
        val contentLength = (rangeEnd - rangeStart + 1L).coerceAtLeast(0L)
        val boundedStream = BoundedInputStream(file, rangeStart, contentLength)
        val headers = mutableMapOf(
            "Access-Control-Allow-Origin" to "*",
            "Access-Control-Expose-Headers" to "Content-Range, Content-Length, Accept-Ranges",
            "Accept-Ranges" to "bytes",
            "Content-Type" to mimeType,
            "Content-Range" to "bytes $rangeStart-$rangeEnd/$fileLength",
            "Content-Length" to contentLength.toString(),
            "Cache-Control" to "no-cache"
        )
        val encoding = if (isTextMime(mimeType)) "UTF-8" else null
        return WebResourceResponse(mimeType, encoding, 206, "Partial Content", headers, boundedStream)
    }

    private fun getMimeType(fileName: String): String {
        val ext = fileName.substringAfterLast('.', "").lowercase()
        return when (ext) {
            "webp" -> "image/webp"
            "png" -> "image/png"
            "jpg", "jpeg" -> "image/jpeg"
            "mp4" -> "video/mp4"
            "wav" -> "audio/wav"
            "mp3" -> "audio/mpeg"
            "ogg" -> "audio/ogg"
            "txt", "stage_style" -> "text/plain; charset=utf-8"
            "json" -> "application/json"
            "css", "scss" -> "text/css"
            "js", "mjs" -> "text/javascript"
            "svg" -> "image/svg+xml"
            "ico" -> "image/x-icon"
            "woff", "woff2" -> "font/woff2"
            "ttf" -> "font/ttf"
            else -> "application/octet-stream"
        }
    }

    inner class AndroidBridge {
        @JavascriptInterface
        fun getToolbarInsets(): String = toolbarInsets

        @JavascriptInterface
        fun isAppInForeground(): Boolean = appInForeground

        @JavascriptInterface
        fun setOrientation(orientation: String) {
            runOnUiThread {
                if (orientation.equals("portrait", ignoreCase = true)) {
                    requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
                    Log.i(TAG, "Switched to portrait (SENSOR_PORTRAIT)")
                } else {
                    requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                    Log.i(TAG, "Switched to landscape (SENSOR_LANDSCAPE)")
                }
            }
        }

        @JavascriptInterface
        fun openResourcePicker() {
            runOnUiThread { openFolderPicker() }
        }

        @JavascriptInterface
        fun getExternalStoragePath(): String {
            return activeGameDir?.absolutePath ?: getExternalFilesDir(null)?.absolutePath ?: ""
        }

        @JavascriptInterface
        fun isExternalAssetsReady(): Boolean {
            val dir = activeGameDir ?: resolveActiveGameDir()
            return isValidGameDir(dir)
        }

        @JavascriptInterface
        fun getVersionInfo(): String = "${BuildConfig.APPLICATION_ID}/${BuildConfig.VERSION_NAME}"
    }

    private fun getBlobData(url: String) {
        val quotedUrl = url.replace("'", "\\'")
        val script = """
            (() => {
              const xhr = new XMLHttpRequest();
              xhr.open('GET', '$quotedUrl', true);
              xhr.responseType = 'blob';
              xhr.onload = () => {
                if (xhr.status !== 200) return;
                const reader = new FileReader();
                reader.onloadend = () => {
                  const res = String(reader.result || '').replace(/^data:/, '').split(';base64,');
                  if (res[0] === 'application/json' && res[1]) Export.getSaveData(res[1]);
                };
                reader.readAsDataURL(xhr.response);
              };
              xhr.send();
            })();
        """.trimIndent()
        webView.evaluateJavascript(script, null)
    }

    inner class ExportInterface {
        @JavascriptInterface
        fun getSaveData(data: String) {
            pendingSaveData = String(Base64.decode(data, Base64.DEFAULT))
            runOnUiThread {
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "application/json"
                    putExtra(Intent.EXTRA_TITLE, "${getString(R.string.app_name)} - save.json")
                }
                saveCreateLauncher.launch(intent)
            }
        }
    }

    private fun writeSaveFile(intent: Intent?) {
        try {
            val uri = intent?.data ?: return
            contentResolver.openOutputStream(uri)?.use { out ->
                out.write((pendingSaveData ?: "").toByteArray())
                out.flush()
            }
        } catch (_: Exception) {
            Toast.makeText(applicationContext, "存档导出失败", Toast.LENGTH_LONG).show()
        }
    }

    override fun onPause() {
        appInForeground = false
        webView.evaluateJavascript("window.webgalSetAppForeground && window.webgalSetAppForeground(false)", null)
        webView.pauseTimers()
        webView.onPause()
        super.onPause()
    }

    override fun onResume() {
        appInForeground = true
        webView.resumeTimers()
        webView.onResume()
        super.onResume()
        applyFullscreen()
        webView.evaluateJavascript("window.webgalSetAppForeground && window.webgalSetAppForeground(true)", null)

        val pending = pendingFolderToApply
        if (pending != null && hasStoragePermission()) {
            pendingFolderToApply = null
            applyGameDirectory(pending)
        } else if (activeGameDir == null) {
            val found = resolveActiveGameDir()
            if (found != null) {
                activeGameDir = found
                Toast.makeText(this, "已挂载资源包: ${found.absolutePath}", Toast.LENGTH_SHORT).show()
                loadGamePage(forceReload = true)
            }
        }
    }

    private fun isValidGameDir(dir: File?): Boolean {
        if (dir == null || !dir.isDirectory) return false
        return File(dir, "config.txt").isFile &&
            File(dir, "scene").isDirectory &&
            File(dir, "map.json").isFile &&
            File(dir, "shop.json").isFile
    }

    private fun resolveGameDirFromFolder(folder: File?): File? {
        if (folder == null || !folder.exists()) return null
        if (isValidGameDir(folder)) return folder
        val sub = File(folder, "game")
        return if (isValidGameDir(sub)) sub else null
    }

    private fun resolveActiveGameDir(): File? {
        val prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val savedPath = prefs.getString("custom_game_path", null)
        if (!savedPath.isNullOrEmpty()) {
            val resolved = resolveGameDirFromFolder(File(savedPath))
            if (resolved != null) return resolved
        }

        val extFilesDir = getExternalFilesDir(null)
        for (rel in listOf("game", "webgal/game")) {
            val candidate = File(extFilesDir, rel)
            if (isValidGameDir(candidate)) return candidate
        }

        if (hasStoragePermission()) {
            try {
                val extStorage = Environment.getExternalStorageDirectory()
                val candidates = listOf(
                    File(extStorage, "Chobits_game"),
                    File(extStorage, "Download/Chobits_game"),
                    File(extStorage, "Download/game"),
                    File(extStorage, "Documents/Chobits_game"),
                    File(extStorage, "Documents/game"),
                    File(extStorage, "game")
                )
                for (cand in candidates) {
                    val resolved = resolveGameDirFromFolder(cand)
                    if (resolved != null) {
                        prefs.edit().putString("custom_game_path", resolved.absolutePath).apply()
                        Log.i(TAG, "Auto-mounted public game dir: ${resolved.absolutePath}")
                        return resolved
                    }
                }
            } catch (e: Exception) {
                Log.w(TAG, "Public storage scan failed: ${e.message}")
            }
        }
        return null
    }

    private fun hasStoragePermission(): Boolean {
        return when {
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.R -> Environment.isExternalStorageManager()
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ->
                checkSelfPermission(android.Manifest.permission.READ_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED
            else -> true
        }
    }

    private fun requestStoragePermissionAndApply(folder: File) {
        if (hasStoragePermission()) {
            applyGameDirectory(folder)
            return
        }
        pendingFolderToApply = folder
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            AlertDialog.Builder(this)
                .setTitle("需要文件访问权限")
                .setMessage("您选择的资源位于外部目录：\n${folder.absolutePath}\n\nAndroid 11+ 需要授予「所有文件访问权限」才能直接读取外置目录。\n也可以将资源解压到应用私有目录免权限运行。")
                .setPositiveButton("去开启") { _, _ ->
                    val intent = try {
                        Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                            data = Uri.parse("package:$packageName")
                        }
                    } catch (_: Exception) {
                        Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                    }
                    startActivity(intent)
                }
                .setNegativeButton("取消") { _, _ -> pendingFolderToApply = null }
                .show()
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            storagePermissionLauncher.launch(
                arrayOf(
                    android.Manifest.permission.READ_EXTERNAL_STORAGE,
                    android.Manifest.permission.WRITE_EXTERNAL_STORAGE
                )
            )
        }
    }

    private fun applyGameDirectory(folder: File) {
        val resolved = resolveGameDirFromFolder(folder)
        if (resolved != null) {
            getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .edit()
                .putString("custom_game_path", resolved.absolutePath)
                .apply()
            activeGameDir = resolved
            Log.i(TAG, "Bound game directory: ${resolved.absolutePath}")
            Toast.makeText(this, "已挂载资源目录:\n${resolved.absolutePath}", Toast.LENGTH_SHORT).show()
            loadGamePage(forceReload = true)
        } else {
            AlertDialog.Builder(this)
                .setTitle("未找到有效素材")
                .setMessage("所选文件夹未检测到核心特征（config.txt / scene / map.json / shop.json）：\n${folder.absolutePath}")
                .setPositiveButton("重新选择") { _, _ -> openFolderPicker() }
                .setNegativeButton("取消") { _, _ ->
                    if (activeGameDir == null) showMissingResourceDialog()
                }
                .show()
        }
    }

    private fun openFolderPicker() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        }
        try {
            folderPickerLauncher.launch(intent)
        } catch (e: Exception) {
            Toast.makeText(this, "无法打开目录选择器: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun openZipPicker() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(
                Intent.EXTRA_MIME_TYPES,
                arrayOf("application/zip", "application/x-zip-compressed", "application/octet-stream")
            )
        }
        try {
            zipPickerLauncher.launch(intent)
        } catch (e: Exception) {
            Toast.makeText(this, "无法打开文件选择器: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun takeReadPermission(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: Exception) {
        }
    }

    private fun getPathFromTreeUri(uri: Uri): String? {
        return try {
            val docId = DocumentsContract.getTreeDocumentId(uri) ?: return null
            val split = docId.split(":", limit = 2)
            if (split.size < 2) return null
            val type = split[0]
            val rel = split[1]
            if ("primary".equals(type, ignoreCase = true)) {
                "${Environment.getExternalStorageDirectory().absolutePath}/$rel"
            } else {
                "/storage/$type/$rel"
            }
        } catch (e: Exception) {
            Log.e(TAG, "Tree URI decode error: $uri", e)
            null
        }
    }

    private fun handleSelectedFolder(treeUri: Uri) {
        val posixPath = getPathFromTreeUri(treeUri)
        if (posixPath != null) {
            requestStoragePermissionAndApply(File(posixPath))
        } else {
            Toast.makeText(this, "未能解析所选目录路径，请重试", Toast.LENGTH_LONG).show()
        }
    }

    private fun detectGameZipFile(): File? {
        if (!hasStoragePermission()) return null
        return try {
            val ext = Environment.getExternalStorageDirectory()
            listOf(
                File(ext, "chobits_game.zip"),
                File(ext, "Download/chobits_game.zip"),
                File(ext, "Chobits_game/chobits_game.zip"),
                File(ext, "game.zip"),
                File(ext, "Download/game.zip")
            ).firstOrNull { it.isFile && it.length() > 10 * 1024 * 1024L }
        } catch (_: Exception) {
            null
        }
    }

    private fun showFoundZipPrompt(zipFile: File) {
        AlertDialog.Builder(this)
            .setTitle("检测到游戏资源包")
            .setMessage("发现资源压缩包：\n${zipFile.absolutePath}\n\n是否立即解压到免权限私有沙盒并开始游戏？")
            .setCancelable(false)
            .setPositiveButton("一键解压") { _, _ -> extractZipAndApply(Uri.fromFile(zipFile)) }
            .setNegativeButton("手动选择") { _, _ -> showMissingResourceDialog() }
            .show()
    }

    private fun queryZipByteLength(uri: Uri): Long {
        if (uri.scheme == "file") {
            uri.path?.let { return File(it).length() }
        }
        return runCatching {
            contentResolver.openAssetFileDescriptor(uri, "r")?.use { it.length } ?: -1L
        }.getOrDefault(-1L)
    }

    private fun extractZipAndApply(zipUri: Uri) {
        val dp = resources.displayMetrics.density
        val pad = (20 * dp).toInt()
        val msgView = TextView(this).apply { text = "正在准备解压，请保持界面在前台…" }
        val bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 1000
            progress = 0
            isIndeterminate = false
        }
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, (12 * dp).toInt(), pad, pad)
            addView(msgView)
            addView(bar)
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle("正在解压《人形电脑天使心》资源包")
            .setView(box)
            .setCancelable(false)
            .show()

        Thread {
            try {
                val totalBytes = queryZipByteLength(zipUri)
                val rawStream = contentResolver.openInputStream(zipUri)
                    ?: throw IllegalStateException("无法读取所选压缩包")
                val counter = CountingInputStream(BufferedInputStream(rawStream, 256 * 1024))
                val targetBase = File(getExternalFilesDir(null), "game").apply { mkdirs() }
                val baseCanonical = targetBase.canonicalPath + File.separator
                val buffer = ByteArray(256 * 1024)
                var filesDone = 0
                var lastUiUpdate = 0L

                ZipInputStream(counter).use { zipIn ->
                    var entry: ZipEntry? = zipIn.nextEntry
                    while (entry != null) {
                        val rawName = entry.name.replace('\\', '/')
                        val normalized = if (rawName.startsWith("game/")) rawName.removePrefix("game/") else rawName
                        if (normalized.isNotEmpty() && !normalized.startsWith("..") && !normalized.startsWith("/")) {
                            val outFile = File(targetBase, normalized)
                            if (!outFile.canonicalPath.startsWith(baseCanonical)) {
                                throw SecurityException("非法路径: $rawName")
                            }
                            if (entry.isDirectory) {
                                outFile.mkdirs()
                            } else {
                                outFile.parentFile?.mkdirs()
                                FileOutputStream(outFile).use { fos ->
                                    var len: Int
                                    while (zipIn.read(buffer).also { len = it } != -1) {
                                        fos.write(buffer, 0, len)
                                    }
                                }
                                filesDone++
                            }
                        }
                        zipIn.closeEntry()

                        val now = System.currentTimeMillis()
                        if (now - lastUiUpdate >= 120L) {
                            lastUiUpdate = now
                            val readMb = counter.bytesRead / (1024 * 1024)
                            val totalMb = if (totalBytes > 0) totalBytes / (1024 * 1024) else -1L
                            val pct = if (totalBytes > 0) {
                                ((counter.bytesRead * 1000L) / totalBytes).toInt().coerceIn(0, 1000)
                            } else {
                                0
                            }
                            val tailName = normalized.substringAfterLast('/')
                            runOnUiThread {
                                bar.isIndeterminate = totalBytes <= 0
                                bar.progress = pct
                                msgView.text = if (totalMb > 0) {
                                    "已解压 $readMb / $totalMb MB ($filesDone 文件)\n$tailName"
                                } else {
                                    "已解压 $readMb MB ($filesDone 文件)\n$tailName"
                                }
                            }
                        }
                        entry = zipIn.nextEntry
                    }
                }

                runOnUiThread {
                    dialog.dismiss()
                    Toast.makeText(this, "解压完成，正在启动游戏", Toast.LENGTH_SHORT).show()
                    applyGameDirectory(targetBase)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Zip extract failed", e)
                runOnUiThread {
                    dialog.dismiss()
                    val rawMsg = e.message ?: ""
                    val hint = if (e is SecurityException || rawMsg.contains("EACCES", true) || rawMsg.contains("Permission denied", true)) {
                        "写入权限受限（可能存在旧属主目录冲突），请清除或更换挂载目录后重试。"
                    } else {
                        "请确认存储剩余空间不少于 3.0 GB。"
                    }
                    AlertDialog.Builder(this)
                        .setTitle("解压失败")
                        .setMessage("解压中断：$rawMsg\n$hint")
                        .setPositiveButton("重试") { _, _ -> openZipPicker() }
                        .setNegativeButton("取消") { _, _ ->
                            if (activeGameDir == null) showMissingResourceDialog()
                        }
                        .show()
                }
            }
        }.start()
    }

    private fun showQuickResourceMenu() {
        val options = arrayOf("重新选择/解压主素材包", "检查系统文件访问权限", "返回游戏")
        AlertDialog.Builder(this)
            .setTitle("资源管理菜单")
            .setItems(options) { _, which ->
                when (which) {
                    0 -> showMissingResourceMenuFromUser()
                    1 -> {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                            startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                                data = Uri.parse("package:$packageName")
                            })
                        } else {
                            Toast.makeText(this, "Android 10 及以下无需单独开启所有文件权限", Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            }
            .show()
    }

    private fun showMissingResourceMenuFromUser() {
        AlertDialog.Builder(this)
            .setTitle("选择《人形电脑天使心》资源")
            .setMessage("当前挂载目录：\n${activeGameDir?.absolutePath ?: "未挂载"}")
            .setPositiveButton("选择 chobits_game.zip") { _, _ -> openZipPicker() }
            .setNeutralButton("选择已解压目录") { _, _ -> openFolderPicker() }
            .setNegativeButton("取消", null)
            .show()
    }

    private fun showMissingResourceDialog() {
        val defaultSandbox = File(getExternalFilesDir(null), "game").absolutePath
        AlertDialog.Builder(this)
            .setTitle("请挂载《人形电脑天使心》资源包")
            .setMessage(
                "APK 壳已就绪，尚未检测到外部 game 素材目录。\n\n" +
                    "推荐选择 chobits_game.zip 一键解压至免权限沙盒：\n$defaultSandbox\n\n" +
                    "也可直接选择已推送/解压好的 game 目录。"
            )
            .setCancelable(false)
            .setPositiveButton("选择 ZIP 解压") { _, _ -> openZipPicker() }
            .setNeutralButton("选择已解压目录") { _, _ -> openFolderPicker() }
            .setNegativeButton("查看沙盒路径") { _, _ ->
                AlertDialog.Builder(this)
                    .setTitle("免权限私有沙盒路径")
                    .setMessage("将完整 game 文件夹放入以下目录即可免权限直接启动：\n$defaultSandbox")
                    .setPositiveButton("返回") { _, _ -> showMissingResourceDialog() }
                    .show()
            }
            .show()
    }

    private fun applyFullscreen() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.insetsController?.let { ctrl ->
                ctrl.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                ctrl.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = (
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                )
        }
    }

    companion object {
        private const val TAG = "ChobitsMain"
        private const val CONSOLE_TAG = "ChobitsWebConsole"
        private const val PREFS_NAME = "chobits_pref"
        private const val GAME_PATH_PREFIX = "/assets/webgal/game/"
    }
}
