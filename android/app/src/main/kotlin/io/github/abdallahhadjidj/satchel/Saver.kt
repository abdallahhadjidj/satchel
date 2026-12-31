package io.github.abdallahhadjidj.satchel

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.util.Log
import android.webkit.CookieManager
import android.webkit.MimeTypeMap
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/** A file served by Satchel (`path`, without the address) and the name to save it under. */
class SaveFile(val path: String, val name: String)

/** Saves files from Satchel's server to the phone's gallery and Downloads. */
object Saver {
    var address = ""
    private val workers = Executors.newFixedThreadPool(3)
    private val main = Handler(Looper.getMainLooper())
    var active = 0
        private set

    /** Calls `done` with null, or with what went wrong. */
    fun save(context: Context, files: List<SaveFile>, done: (String?) -> Unit) = run(context, done) { app ->
        for (file in files) store(app, file)
    }

    /** Follows a ZIP job until it is finished, then saves the ZIP. */
    fun saveZip(context: Context, job: String, done: (String?) -> Unit) = run(context, done) { app ->
        while (true) {
            val status = open("/download/status/$job").let { JSONObject(it.inputStream.bufferedReader().use { r -> r.readText() }) }
            when (status.getString("state")) {
                "done" -> break
                "running" -> SaveService.progress("Creating a ZIP", status.optInt("done"), status.optInt("total"))
                "cancelled" -> return@run
                else -> throw IOException(status.optString("error", "The ZIP failed."))
            }
            Thread.sleep(1000)
        }
        SaveService.progress("Saving the ZIP", 0, 0)
        val name = store(app, SaveFile("/download/file/$job", "satchel.zip"))
        SaveService.announce(app, "ZIP saved", "Downloads/Satchel/$name")
    }

    private fun run(context: Context, done: (String?) -> Unit, work: (Context) -> Unit) {
        val app = context.applicationContext
        // Keeps Android from pausing Satchel while it works in the background.
        if (active++ == 0) SaveService.start(app)
        workers.execute {
            val problem = try {
                work(app)
                null
            } catch (e: Exception) {
                Log.w("Satchel", "save failed", e)
                (e as? Refused)?.message ?: "Couldn't save this. Check your connection and free space."
            }
            main.post {
                if (--active == 0) SaveService.stop()
                done(problem)
            }
        }
    }

    private class Refused(message: String) : IOException(message)

    private fun open(path: String): HttpURLConnection {
        val connection = URL(address + path).openConnection() as HttpURLConnection
        connection.setRequestProperty("Cookie", CookieManager.getInstance().getCookie(address) ?: "")
        connection.connectTimeout = 10_000
        connection.readTimeout = 60_000
        if (connection.responseCode == 200) return connection
        val answer = connection.errorStream?.bufferedReader()?.use { it.readText() } ?: ""
        throw Refused(runCatching { JSONObject(answer).getString("error") }.getOrDefault("The file isn't available any more."))
    }

    private fun store(context: Context, file: SaveFile): String {
        val connection = open(file.path)
        // ZIPs are named by the server.
        val name = Regex("filename=\"?([^\";]+)").find(connection.getHeaderField("Content-Disposition") ?: "")
            ?.groupValues?.get(1)?.takeIf { file.path.startsWith("/download/file/") } ?: file.name
        val extension = name.substringAfterLast('.', "").lowercase()
        val type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension) ?: connection.contentType ?: "application/octet-stream"
        val size = connection.getHeaderField("Content-Length")?.toLongOrNull()
        connection.inputStream.use { input ->
            write(context, name.replace(Regex("[\\\\/:*?\"<>|]"), "_"), type) { output ->
                val copied = input.copyTo(output, 256 * 1024)
                if (copied == 0L || (size != null && copied != size)) throw IOException("got $copied of $size bytes")
            }
        }
        return name
    }

    private fun write(context: Context, name: String, type: String, copy: (OutputStream) -> Unit) {
        val folder = when (type.substringBefore('/')) {
            "image" -> Environment.DIRECTORY_PICTURES
            "video" -> Environment.DIRECTORY_MOVIES
            "audio" -> Environment.DIRECTORY_MUSIC
            else -> Environment.DIRECTORY_DOWNLOADS
        }
        if (Build.VERSION.SDK_INT < 29) return writeOldStyle(context, folder, name, type, copy)
        val shelf: Uri = when (folder) {
            Environment.DIRECTORY_PICTURES -> MediaStore.Images.Media.EXTERNAL_CONTENT_URI
            Environment.DIRECTORY_MOVIES -> MediaStore.Video.Media.EXTERNAL_CONTENT_URI
            Environment.DIRECTORY_MUSIC -> MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
            else -> MediaStore.Downloads.EXTERNAL_CONTENT_URI
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(shelf, ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            put(MediaStore.MediaColumns.MIME_TYPE, type)
            put(MediaStore.MediaColumns.RELATIVE_PATH, "$folder/Satchel")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }) ?: throw IOException("no place to save to")
        try {
            (resolver.openOutputStream(uri) ?: throw IOException("can't write")).use(copy)
            resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        } catch (e: Exception) {
            resolver.delete(uri, null, null)
            throw e
        }
    }

    @Suppress("DEPRECATION")
    private fun writeOldStyle(context: Context, folder: String, name: String, type: String, copy: (OutputStream) -> Unit) {
        val home = File(Environment.getExternalStoragePublicDirectory(folder), "Satchel").apply { mkdirs() }
        val base = name.substringBeforeLast('.')
        val extension = name.substringAfterLast('.', "bin")
        val file = generateSequence(0) { it + 1 }
            .map { File(home, if (it == 0) name else "$base ($it).$extension") }.first { !it.exists() }
        try {
            file.outputStream().use(copy)
        } catch (e: Exception) {
            file.delete()
            throw e
        }
        MediaScannerConnection.scanFile(context, arrayOf(file.path), arrayOf(type), null)
    }
}

/** Visible while files are being saved, so Android lets Satchel finish in the background. */
class SaveService : Service() {
    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        running = this
        val notification = notification(this, WORKING, "Saving…").setOngoing(true).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(WORK_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(WORK_ID, notification)
        if (Saver.active == 0) stopSelf()           // it was all done before the service came up
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) = stopSelf()

    override fun onDestroy() {
        running = null
        super.onDestroy()
    }

    companion object {
        private const val WORKING = "working"
        private const val FINISHED = "finished"
        private const val WORK_ID = 1

        @Volatile
        private var running: SaveService? = null

        fun start(context: Context) {
            val intent = Intent(context, SaveService::class.java)
            try {
                if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent) else context.startService(intent)
            } catch (e: IllegalStateException) {
                Log.w("Satchel", "saving without a notification", e)      // not on screen any more
            }
        }

        fun stop() {
            running?.stopSelf()
        }

        fun progress(title: String, done: Int, total: Int) {
            val service = running ?: return
            manager(service).notify(WORK_ID, notification(service, WORKING, title).setOngoing(true)
                .setContentText(if (total > 0) "$done of $total" else null)
                .setProgress(total, done, total == 0).build())
        }

        fun announce(context: Context, title: String, text: String) =
            manager(context).notify(text.hashCode(), notification(context, FINISHED, title).setContentText(text).setAutoCancel(true).build())

        private fun manager(context: Context) = context.getSystemService(NotificationManager::class.java)

        private fun notification(context: Context, channel: String, title: String): Notification.Builder {
            val builder = if (Build.VERSION.SDK_INT >= 26) {
                manager(context).createNotificationChannel(if (channel == WORKING)
                    NotificationChannel(WORKING, "Saving in progress", NotificationManager.IMPORTANCE_LOW)
                else NotificationChannel(FINISHED, "Finished ZIPs", NotificationManager.IMPORTANCE_DEFAULT))
                Notification.Builder(context, channel)
            } else {
                @Suppress("DEPRECATION")
                Notification.Builder(context)
            }
            val open = PendingIntent.getActivity(context, 0,
                Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
            return builder.setSmallIcon(R.drawable.ic_arrow).setContentTitle(title).setContentIntent(open).setOnlyAlertOnce(true)
        }
    }
}
