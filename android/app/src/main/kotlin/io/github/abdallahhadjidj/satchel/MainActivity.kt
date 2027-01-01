package io.github.abdallahhadjidj.satchel

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.URLUtil
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/** Shows Satchel's pages, served by the Python code running inside this app. */
class MainActivity : Activity() {
    private lateinit var frame: FrameLayout
    private lateinit var web: WebView
    private lateinit var splash: Splash
    private lateinit var satchel: PyObject
    private var address = ""
    private var waitingLink: String? = null         // shared to Satchel before it had started
    private var waitingCall: String? = null         // the page's request that another screen is answering
    private var fullscreen: View? = null
    private var leaveFullscreen: WebChromeClient.CustomViewCallback? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this).apply { visibility = View.INVISIBLE }
        splash = Splash(this)
        frame = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            // Keep the page clear of the system bars and above the keyboard.
            if (Build.VERSION.SDK_INT >= 30) setOnApplyWindowInsetsListener { view, insets ->
                val used = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or
                    WindowInsets.Type.ime())
                view.setPadding(used.left, used.top, used.right, used.bottom)
                WindowInsets.CONSUMED
            } else fitsSystemWindows = true
            addView(web)
            addView(splash)
        }
        setContentView(frame)
        setUpWebView()
        if (savedInstanceState == null) waitingLink = sharedText(intent)

        thread(name = "satchel-start") {
            try {
                if (!Python.isStarted()) {
                    dropDamagedPython()
                    Python.start(AndroidPlatform(applicationContext))
                }
                val version = packageManager.getPackageInfo(packageName, 0).versionName ?: ""
                satchel = Python.getInstance().getModule("satchel.host")
                val (url, cookie) = satchel.callAttr("start", filesDir.path, "phone", version).asList().map { it.toString() }
                runOnUiThread { open(url, cookie) }
            } catch (e: Exception) {
                Log.e(TAG, "start failed", e)
                runOnUiThread { splash.fail("Satchel couldn't start.\n\n${e.message}") }
            }
        }
    }

    /** A phone that lost power right after the first start can be left with empty copies of Python's files.
     *  Python then ends the app at each start, so remove them: it unpacks them again. */
    private fun dropDamagedPython() {
        val folder = File(filesDir, "chaquopy")
        if (folder.walk().any { it.isFile && it.length() == 0L && it.extension !in setOf("py", "typed") }) {
            Log.w(TAG, "unpacking Python again")
            folder.deleteRecursively()
        }
    }

    override fun onStop() {
        super.onStop()
        web.evaluateJavascript("document.querySelectorAll('video, audio').forEach((m) => m.pause())", null)
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    private fun open(url: String, cookie: String) {
        address = url
        Saver.address = url
        CookieManager.getInstance().setCookie(url, cookie) { web.loadUrl(sharePage(waitingLink) ?: url) }
    }

    // ---- links shared from TikTok, Instagram and other apps

    private fun sharedText(intent: Intent?) =
        if (intent?.action == Intent.ACTION_SEND) intent.getStringExtra(Intent.EXTRA_TEXT) else null

    private fun sharePage(text: String?) = text?.let { "$address/share?text=${Uri.encode(it)}" }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val text = sharedText(intent) ?: return
        if (address.isEmpty()) waitingLink = text else web.loadUrl(sharePage(text)!!)
    }

    // ---- web view

    @SuppressLint("SetJavaScriptEnabled")
    private fun setUpWebView() {
        web.setBackgroundColor(Color.BLACK)
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
        }
        web.addJavascriptInterface(Bridge(), "SatchelNative")
        web.webViewClient = object : WebViewClient() {
            // Only Satchel's own pages open here, so nothing else can reach the bridge.
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (isOurs(request.url)) return false
                if (request.url.scheme == "https" || request.url.scheme == "http") openOutside(request.url)
                return true
            }

            override fun onPageFinished(view: WebView, url: String) {
                web.visibility = View.VISIBLE
                splash.leave()
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            // Nothing instead of Android's grey play sign while a video loads.
            override fun getDefaultVideoPoster(): Bitmap = Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)

            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                fullscreen = view
                leaveFullscreen = callback
                view.setBackgroundColor(Color.BLACK)
                frame.addView(view)
                showBars(false)
            }

            override fun onHideCustomView() {
                frame.removeView(fullscreen ?: return)
                fullscreen = null
                leaveFullscreen = null
                showBars(true)
            }
        }
        // Plain download links, such as a post's sound.
        web.setDownloadListener { url, _, disposition, type, _ ->
            if (!isOurs(Uri.parse(url))) return@setDownloadListener
            val file = SaveFile(url.removePrefix(address), URLUtil.guessFileName(url, disposition, type))
            Saver.save(this, listOf(file)) { problem ->
                runOnUiThread { toast(problem ?: "Saved to your phone") }
            }
        }
    }

    private fun isOurs(uri: Uri) = address.isNotEmpty() && "${uri.scheme}://${uri.encodedAuthority}" == address

    private fun openOutside(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            toast("No app can open this link.")
        }
    }

    private fun showBars(show: Boolean) {
        if (Build.VERSION.SDK_INT >= 30) {
            val bars = WindowInsets.Type.systemBars()
            window.insetsController?.apply {
                systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                if (show) show(bars) else hide(bars)
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = if (show) 0 else
                View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        when {
            fullscreen != null -> leaveFullscreen?.onCustomViewHidden()     // comes back as onHideCustomView
            web.canGoBack() -> web.goBack()         // the page closes its own popups through history first
            else -> moveTaskToBack(true)
        }
    }

    // ---- requests from the page (static/js/app.js)

    private inner class Bridge {
        @JavascriptInterface
        fun readClipboard(): String {
            val clip = getSystemService(ClipboardManager::class.java).primaryClip
            return if (clip == null || clip.itemCount == 0) "" else clip.getItemAt(0).coerceToText(this@MainActivity).toString()
        }

        @JavascriptInterface
        fun tick() = runOnUiThread { web.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS) }

        @JavascriptInterface
        fun call(id: String, method: String, arg: String) = runOnUiThread {
            when (method) {
                "save" -> {
                    val list = JSONArray(arg)
                    val files = List(list.length()) { i ->
                        list.getJSONObject(i).let { SaveFile(it.getString("path"), it.getString("name")) }
                    }
                    withStorage(id) { Saver.save(this@MainActivity, files) { answer(id, it == null, it ?: "Saved") } }
                }
                "saveZip" -> {
                    askToNotify()
                    withStorage(id) { Saver.saveZip(this@MainActivity, arg) { answer(id, it == null, it ?: "Saved") } }
                }
                "signIn" -> {
                    waitingCall = id
                    @Suppress("DEPRECATION")
                    startActivityForResult(Intent(this@MainActivity, SignInActivity::class.java)
                        .putExtra(SignInActivity.PLATFORM, arg), SIGN_IN)
                }
                "signOut" -> python(id) {
                    runOnUiThread { SignInActivity.forget(arg) }
                    satchel.callAttr("sign_out", arg)
                    "Signed out."
                }
                "importCookies" -> pickFiles(id, PICK_COOKIES)
                "readExport" -> pickFiles(id, PICK_EXPORT)
                "checkUpdates" -> python(id) { satchel.callAttr("check_updates").toString() }
                else -> answer(id, false, "This version of the app can't do that.")
            }
        }
    }

    private fun pickFiles(id: String, request: Int) {
        waitingCall = id
        @Suppress("DEPRECATION")
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), request)
    }

    private fun python(id: String, work: () -> String) = thread {
        try {
            answer(id, true, work())
        } catch (e: Exception) {
            Log.w(TAG, "request failed", e)
            answer(id, false, "That didn't work. Check your connection and try again.")
        }
    }

    private fun answer(id: String, ok: Boolean, message: String) = runOnUiThread {
        web.evaluateJavascript("window.satchelApp?.done(${JSONObject.quote(id)}, $ok, ${JSONObject.quote(message)})", null)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val id = waitingCall ?: return
        waitingCall = null
        if (resultCode != RESULT_OK || data == null) return answer(id, false, "Nothing was changed.")
        if (requestCode == SIGN_IN) {
            val platform = data.getStringExtra(SignInActivity.PLATFORM)
            val cookies = data.getStringExtra(SignInActivity.COOKIES)
            python(id) {
                satchel.callAttr("save_session", platform, cookies)
                "Signed in."
            }
            return
        }
        val picked = data.clipData?.let { clip -> List(clip.itemCount) { clip.getItemAt(it).uri } } ?: listOfNotNull(data.data)
        if (requestCode == PICK_EXPORT) {
            python(id) { readExport(picked) }
            return
        }
        python(id) {
            val imported = picked.map { uri ->
                satchel.callAttr("import_cookies", contentResolver.openInputStream(uri)!!.use(::readText)).toString()
            }.filter { it.isNotEmpty() }
            if (imported.isEmpty()) "No TikTok or Instagram cookies in that file." else "Imported: ${imported.joinToString()}"
        }
    }

    /** Python needs real files, so the chosen ones are copied for a moment. Their names say which list they hold. */
    private fun readExport(picked: List<Uri>): String {
        val folder = File(cacheDir, "export").apply { deleteRecursively() }
        try {
            val copies = picked.mapIndexed { n, uri ->
                val name = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "export"
                val copy = File(File(folder, "$n").apply { mkdirs() }, name.replace(Regex("[\\\\/]"), "_"))
                contentResolver.openInputStream(uri)!!.use { input -> copy.outputStream().use { input.copyTo(it) } }
                copy.path
            }
            return satchel.callAttr("read_export", copies.toTypedArray()).toString()
        } finally {
            folder.deleteRecursively()
        }
    }

    private fun readText(input: java.io.InputStream): String {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(16_384)
        while (out.size() < MAX_COOKIE_BYTES) {
            val count = input.read(buffer)
            if (count < 0) break
            out.write(buffer, 0, count)
        }
        return out.toString("UTF-8")
    }

    // ---- permissions

    private var afterPermission: Pair<String, () -> Unit>? = null

    /** Android 9 and older need permission to write to the gallery; newer versions don't. */
    private fun withStorage(id: String, work: () -> Unit) {
        if (Build.VERSION.SDK_INT >= 29 || granted(Manifest.permission.WRITE_EXTERNAL_STORAGE)) return work()
        afterPermission = id to work
        requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), STORAGE)
    }

    private fun askToNotify() {
        if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS))
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTIFY)
    }

    private fun granted(permission: String) = checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode != STORAGE) return
        val (id, work) = afterPermission ?: return
        afterPermission = null
        if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) work()
        else answer(id, false, "Satchel needs the storage permission to save files.")
    }

    private fun toast(message: String) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()

    private companion object {
        const val TAG = "Satchel"
        const val PICK_COOKIES = 1
        const val SIGN_IN = 2
        const val STORAGE = 3
        const val NOTIFY = 4
        const val PICK_EXPORT = 5
        const val MAX_COOKIE_BYTES = 1_000_000
    }
}
