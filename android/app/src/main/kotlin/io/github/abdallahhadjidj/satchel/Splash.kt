package io.github.abdallahhadjidj.satchel

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.os.Build
import android.os.SystemClock
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.view.View
import android.view.animation.PathInterpolator

/**
 * The loading screen: the icon's arrow drops into its bag until the first page is ready.
 * The arrow starts where Android's own launch screen shows it, so one turns into the other.
 */
class Splash(context: Context) : View(context) {
    private val dp = resources.displayMetrics.density
    private val started = SystemClock.uptimeMillis()
    private val moving = Build.VERSION.SDK_INT < 26 || ValueAnimator.areAnimatorsEnabled()
    private val ease = PathInterpolator(0.6f, 0f, 0.2f, 1f)
    private val position = IntArray(2)
    private var problem: StaticLayout? = null
    private var message: String? = null

    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
    private val hole = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK }

    // The logo as in ic_launcher_front.xml, with the arrow apart from the bag.
    private val bag = Path().apply {
        fillType = Path.FillType.EVEN_ODD
        moveTo(68f, 88f)
        lineTo(68f, 76f)
        arcTo(68f, 16f, 188f, 136f, 180f, 180f, false)
        lineTo(188f, 88f)
        lineTo(208f, 88f)
        arcTo(180f, 88f, 236f, 144f, 270f, 90f, false)
        lineTo(236f, 184f)
        arcTo(148f, 140f, 236f, 228f, 0f, 90f, false)
        lineTo(64f, 228f)
        arcTo(20f, 140f, 108f, 228f, 90f, 90f, false)
        lineTo(20f, 116f)
        arcTo(20f, 88f, 76f, 144f, 180f, 90f, false)
        close()
        moveTo(94f, 88f)
        lineTo(94f, 76f)
        arcTo(94f, 42f, 162f, 110f, 180f, 180f, false)
        lineTo(162f, 88f)
        close()
    }
    private val arrow = Path().apply {
        moveTo(94f, 76f)
        lineTo(94f, 132f)
        lineTo(66f, 132f)
        lineTo(128f, 194f)
        lineTo(190f, 132f)
        lineTo(162f, 132f)
        lineTo(162f, 76f)
        close()
    }
    private val name = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textAlign = Paint.Align.CENTER
        textSize = 24 * dp
        letterSpacing = -0.03f
        typeface = Typeface.create("sans-serif-black", Typeface.NORMAL)
    }
    private val small = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(163, 163, 163)
        textSize = 14 * dp
    }

    init {
        setBackgroundColor(Color.BLACK)
        contentDescription = "Loading Satchel"
    }

    fun fail(text: String) {
        message = text
        problem = null
        contentDescription = text
        invalidate()
    }

    fun leave() {
        if (visibility != VISIBLE) return
        animate().alpha(0f).setDuration(220).withEndAction { visibility = GONE }
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        problem = null
    }

    override fun onDraw(canvas: Canvas) {
        getLocationInWindow(position)
        val x = rootView.width / 2f - position[0]
        val y = rootView.height / 2f - position[1]
        val time = SystemClock.uptimeMillis() - started
        val failed = message != null

        // The arrow rests in the bag, falls through its bottom, and a new one comes in through the handle.
        var shift = 0f
        if (moving && !failed) {
            val step = time % CYCLE / CYCLE.toFloat()
            if (step in 0.3f..0.6f) shift = 160 * ease.getInterpolation((step - 0.3f) / 0.3f)
            else if (step > 0.6f) shift = -125 * (1 - ease.getInterpolation((step - 0.6f) / 0.4f))
        }
        canvas.save()
        canvas.translate(x, y)
        canvas.scale(0.64f * dp, 0.64f * dp)
        canvas.translate(-128f, -122f)
        canvas.drawPath(bag, fill)
        canvas.clipRect(0f, 87f, 256f, 228f)
        canvas.translate(0f, shift)
        canvas.drawPath(arrow, hole)
        canvas.restore()

        canvas.drawText("Satchel", x, y + 108 * dp, name)

        val text = message
        if (text != null) {
            val width = (rootView.width - 64 * dp).toInt().coerceAtLeast(1)
            val layout = problem ?: StaticLayout.Builder.obtain(text, 0, text.length, small, width)
                .setAlignment(Layout.Alignment.ALIGN_CENTER).build().also { problem = it }
            canvas.save()
            canvas.translate(x - width / 2f, y + 132 * dp)
            layout.draw(canvas)
            canvas.restore()
            return
        }

        // A short bright piece slides along a thin line.
        val half = 48 * dp
        val barY = y + 136 * dp
        line.strokeWidth = 2 * dp
        line.color = Color.rgb(38, 38, 38)
        canvas.drawLine(x - half, barY, x + half, barY, line)
        if (!moving) return
        val at = ease.getInterpolation(time % CYCLE / CYCLE.toFloat()) * 1.4f - 0.4f
        line.color = Color.WHITE
        canvas.drawLine(x - half + 2 * half * at.coerceAtLeast(0f), barY,
            x - half + 2 * half * (at + 0.4f).coerceAtMost(1f), barY, line)
        if (visibility == VISIBLE) postInvalidateOnAnimation()
    }

    private companion object {
        const val CYCLE = 1300L
    }
}
