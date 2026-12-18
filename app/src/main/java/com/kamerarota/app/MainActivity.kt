package com.kamerarota.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.GeolocationPermissions
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.nio.charset.Charset

/**
 * Tek ekranlık uygulama: arayüz assets/www içindeki web sayfasıdır.
 *
 * https://appassets.androidplatform.net/www/...  -> assets'ten servis edilir
 * https://appassets.androidplatform.net/proxy?u=  -> istek telefonda yerel olarak yapılır
 *    (CORS engeli olmadan kamera listeleri, rota ve HLS yayınları alınabilsin diye).
 *    .m3u8 listelerindeki adresler de proxy üzerinden geçecek şekilde yeniden yazılır.
 */
class MainActivity : Activity() {

    companion object {
        const val HOST = "appassets.androidplatform.net"
        const val BASE = "https://$HOST"
        const val UA = "KameraRota/1.0 (Android; kisisel kullanim)"
        const val REQ_LOC = 42
        private val URI_ATTR = Regex("URI=\"([^\"]+)\"")
    }

    private lateinit var web: WebView
    private lateinit var chrome: WebChromeClient
    private var pendingGeoOrigin: String? = null
    private var pendingGeoCallback: GeolocationPermissions.Callback? = null
    private var customView: View? = null
    private var customViewCallback: WebChromeClient.CustomViewCallback? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.statusBarColor = Color.parseColor("#0F172A")
        window.navigationBarColor = Color.parseColor("#0F172A")

        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) {
            WebView.setWebContentsDebuggingEnabled(true) // chrome://inspect ile hata ayıklama
        }

        web = WebView(this)
        web.setBackgroundColor(Color.parseColor("#0F172A"))
        setContentView(web)

        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            setGeolocationEnabled(true)
            mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
            allowFileAccess = false
            allowContentAccess = false
            loadWithOverviewMode = true
            useWideViewPort = true
            builtInZoomControls = false
            cacheMode = WebSettings.LOAD_DEFAULT
        }

        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                val url = request.url
                if (url.host != HOST) return null
                val path = url.path ?: "/"
                return when {
                    path == "/proxy" -> proxy(
                        url.getQueryParameter("u"),
                        url.getQueryParameter("r"),
                        request.requestHeaders
                    )
                    path.startsWith("/www/") -> asset(path.removePrefix("/"))
                    else -> textResponse(404, "Not Found", "not found")
                }
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val u = request.url
                if (u.host == HOST) return false
                if (!request.isForMainFrame) return false
                // Ana pencerede dış bir adrese gidilirse (kamera sayfası, Google Haritalar vb.) dış uygulamada aç
                openExternal(u)
                return true
            }
        }

        chrome = object : WebChromeClient() {
            override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
                if (hasLocationPermission()) {
                    callback.invoke(origin, true, false)
                } else {
                    pendingGeoOrigin = origin
                    pendingGeoCallback = callback
                    requestPermissions(
                        arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                        REQ_LOC
                    )
                }
            }

            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (customView != null) {
                    callback.onCustomViewHidden()
                    return
                }
                customView = view
                customViewCallback = callback
                (window.decorView as FrameLayout).addView(
                    view,
                    FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                )
            }

            override fun onHideCustomView() {
                customView?.let { (window.decorView as FrameLayout).removeView(it) }
                customView = null
                customViewCallback?.onCustomViewHidden()
                customViewCallback = null
            }

            // Videolar yüklenirken çıkan gri "oynat" simgesini gizle
            override fun getDefaultVideoPoster(): Bitmap =
                Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)
        }
        web.webChromeClient = chrome

        if (!hasLocationPermission()) {
            requestPermissions(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                REQ_LOC
            )
        }

        if (savedInstanceState == null) web.loadUrl("$BASE/www/index.html")
        else web.restoreState(savedInstanceState)
    }

    // ---------- Yerel proxy ----------

    private fun proxy(target: String?, referer: String?, reqHeaders: Map<String, String>?): WebResourceResponse {
        if (target == null || !(target.startsWith("http://") || target.startsWith("https://"))) {
            return textResponse(400, "Bad Request", "gecersiz adres")
        }
        return try {
            var current = URL(target)
            var conn = openConn(current, referer, reqHeaders)
            var redirects = 0
            while (conn.responseCode in 300..399 && redirects < 6) {
                val loc = conn.getHeaderField("Location") ?: break
                current = URL(current, loc)
                conn.disconnect()
                conn = openConn(current, referer, reqHeaders)
                redirects++
            }

            val rawCode = conn.responseCode
            val code = if (rawCode in 300..399 || rawCode !in 100..599) 502 else rawCode
            val reason = conn.responseMessage?.takeIf { it.isNotBlank() } ?: if (code < 400) "OK" else "Error"
            val contentType = conn.contentType ?: "application/octet-stream"
            val mime = contentType.substringBefore(';').trim().ifEmpty { "application/octet-stream" }
            val charsetName = Regex("charset=([^;]+)", RegexOption.IGNORE_CASE)
                .find(contentType)?.groupValues?.get(1)?.trim()?.trim('"')
            val headers = mutableMapOf(
                "Access-Control-Allow-Origin" to "*",
                "Cache-Control" to "no-cache",
                "X-Final-Url" to current.toString()
            )
            conn.getHeaderField("Content-Range")?.let { headers["Content-Range"] = it }

            val body: InputStream = if (rawCode >= 400) {
                conn.errorStream ?: ByteArrayInputStream(ByteArray(0))
            } else conn.inputStream

            val looksLikePlaylist = mime.contains("mpegurl", ignoreCase = true) ||
                current.path.endsWith(".m3u8", ignoreCase = true) ||
                current.path.endsWith(".m3u", ignoreCase = true)

            if (looksLikePlaylist && code in 200..299) {
                val cs = try { Charset.forName(charsetName ?: "UTF-8") } catch (e: Exception) { Charsets.UTF_8 }
                val text = body.bufferedReader(cs).use { it.readText() }
                val out = if (text.trimStart().startsWith("#EXTM3U")) rewritePlaylist(text, current, referer) else text
                return WebResourceResponse(
                    "application/vnd.apple.mpegurl", "utf-8", code, reason, headers,
                    ByteArrayInputStream(out.toByteArray(Charsets.UTF_8))
                )
            }
            WebResourceResponse(mime, charsetName, code, reason, headers, body)
        } catch (e: Exception) {
            textResponse(502, "Bad Gateway", "${e.javaClass.simpleName}: ${e.message}")
        }
    }

    private fun openConn(url: URL, referer: String?, reqHeaders: Map<String, String>?): HttpURLConnection {
        val conn = url.openConnection() as HttpURLConnection
        conn.instanceFollowRedirects = false
        conn.connectTimeout = 10_000
        conn.readTimeout = 25_000
        conn.setRequestProperty("User-Agent", UA)
        conn.setRequestProperty("Accept", reqHeaders?.get("Accept") ?: "*/*")
        reqHeaders?.get("Range")?.let { conn.setRequestProperty("Range", it) }
        if (!referer.isNullOrBlank()) conn.setRequestProperty("Referer", referer)
        return conn
    }

    private fun rewritePlaylist(text: String, base: URL, referer: String?): String =
        text.lineSequence().joinToString("\n") { raw ->
            val line = raw.trimEnd('\r')
            when {
                line.isBlank() -> line
                line.startsWith("#") -> URI_ATTR.replace(line) { m ->
                    "URI=\"" + wrap(base, m.groupValues[1], referer) + "\""
                }
                else -> wrap(base, line.trim(), referer)
            }
        }

    private fun wrap(base: URL, ref: String, referer: String?): String = try {
        val abs = URL(base, ref).toString()
        val r = if (referer.isNullOrBlank()) "" else "&r=" + URLEncoder.encode(referer, "UTF-8")
        "$BASE/proxy?u=" + URLEncoder.encode(abs, "UTF-8") + r
    } catch (e: Exception) {
        ref
    }

    private fun asset(path: String): WebResourceResponse {
        val mime = when {
            path.endsWith(".html") -> "text/html"
            path.endsWith(".js") -> "application/javascript"
            path.endsWith(".css") -> "text/css"
            path.endsWith(".json") -> "application/json"
            path.endsWith(".svg") -> "image/svg+xml"
            path.endsWith(".png") -> "image/png"
            else -> "application/octet-stream"
        }
        return try {
            WebResourceResponse(mime, "utf-8", assets.open(path))
        } catch (e: IOException) {
            textResponse(404, "Not Found", "asset yok: $path")
        }
    }

    private fun textResponse(code: Int, reason: String, body: String) = WebResourceResponse(
        "text/plain", "utf-8", code, reason,
        mapOf("Access-Control-Allow-Origin" to "*"),
        ByteArrayInputStream(body.toByteArray(Charsets.UTF_8))
    )

    // ---------- Yardımcılar ----------

    private fun openExternal(u: Uri) {
        try {
            val intent = if (u.scheme == "intent") Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME)
            else Intent(Intent.ACTION_VIEW, u)
            startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            web.evaluateJavascript("window.toast && toast('Bu bağlantıyı açacak uygulama yok')", null)
        } catch (e: Exception) {
            // yok say
        }
    }

    private fun hasLocationPermission(): Boolean =
        checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED ||
            checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_LOC) {
            val ok = grantResults.any { it == PackageManager.PERMISSION_GRANTED }
            val origin = pendingGeoOrigin
            if (origin != null) pendingGeoCallback?.invoke(origin, ok, false)
            pendingGeoCallback = null
            pendingGeoOrigin = null
            if (ok) web.evaluateJavascript("window.onLocationPermission && onLocationPermission()", null)
        }
    }

    @Deprecated("Geriye dönük uyumluluk için")
    override fun onBackPressed() {
        if (customView != null) {
            chrome.onHideCustomView()
            return
        }
        web.evaluateJavascript("(window.onAndroidBack && window.onAndroidBack()) ? '1' : '0'") { result ->
            if (result == null || !result.contains("1")) finish()
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    override fun onPause() {
        web.onPause()
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        web.onResume()
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }
}
