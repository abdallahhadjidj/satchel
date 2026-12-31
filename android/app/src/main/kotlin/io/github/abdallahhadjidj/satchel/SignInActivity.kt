package io.github.abdallahhadjidj.satchel

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView

/** The platform's own sign-in page. Once it has set a session cookie, the cookies go back to Satchel. */
class SignInActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var where: TextView
    private lateinit var platform: String

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        platform = intent.getStringExtra(PLATFORM)?.takeIf { it in PAGES } ?: return finish()
        forget(platform)            // an expired session must not look like a new one

        where = TextView(this).apply {
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            setPadding(24, 28, 24, 28)
        }
        web = WebView(this)
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            fitsSystemWindows = true
            setBackgroundColor(Color.BLACK)
            addView(where)
            addView(web, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        })
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            // Sign-in pages turn embedded browsers away.
            userAgentString = userAgentString.replace("; wv)", ")").replace(Regex("Version/\\S+ "), "")
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true)
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) =
                request.url.scheme != "https"       // no "open in the app" links

            override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) = check(url)
            override fun onPageFinished(view: WebView, url: String) = check(url)
        }
        web.loadUrl(PAGES.getValue(platform).login)
    }

    private fun check(url: String) {
        where.text = android.net.Uri.parse(url).host
        val cookies = CookieManager.getInstance().getCookie(home(platform)) ?: return
        if (isFinishing || cookies.split(";").none { it.trim().matches(Regex("${PAGES.getValue(platform).session}=[^\"]{8,}")) }) return
        setResult(RESULT_OK, Intent().putExtra(PLATFORM, platform).putExtra(COOKIES, cookies))
        finish()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else finish()
    }

    override fun onDestroy() {
        if (::web.isInitialized) web.destroy()
        super.onDestroy()
    }

    companion object {
        const val PLATFORM = "platform"
        const val COOKIES = "cookies"

        /** Where to sign in, and the cookie that is there only afterwards. */
        private class Page(val login: String, val session: String)
        private val PAGES = mapOf(
            "instagram" to Page("https://www.instagram.com/accounts/login/", "sessionid"),
            "tiktok" to Page("https://www.tiktok.com/login/phone-or-email/email", "sessionid"),
        )

        private fun home(platform: String) = "https://www.$platform.com/"

        /** Remove a platform's cookies from the web view. */
        fun forget(platform: String) {
            val jar = CookieManager.getInstance()
            for (cookie in jar.getCookie(home(platform))?.split(";") ?: return) {
                val name = cookie.substringBefore("=").trim()
                jar.setCookie(home(platform), "$name=; Max-Age=0; Path=/; Secure")
                jar.setCookie(home(platform), "$name=; Max-Age=0; Path=/; Secure; Domain=.$platform.com")
            }
            jar.flush()
        }
    }
}
