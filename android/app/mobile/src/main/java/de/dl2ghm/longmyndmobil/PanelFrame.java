package de.dl2ghm.longmyndmobil;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.drawable.GradientDrawable;

/** Draw the same stroke as the spectrum and chat above the entire receiver.
 * Mask the texture at the corners even on devices that ignore outline clipping.
 */
final class PanelFrame extends GradientDrawable {
    private final Paint mask=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path corners=new Path();
    private final float radius;

    PanelFrame(int surround,int border,int radius,int stroke){
        this.radius=radius;
        mask.setColor(surround);
        setColor(Color.TRANSPARENT);
        setCornerRadius(radius);
        setStroke(stroke,border);
    }

    @Override protected void onBoundsChange(Rect bounds){
        super.onBoundsChange(bounds);
        RectF box=new RectF(bounds);
        float r=Math.min(radius,Math.min(box.width(),box.height())/2f);
        corners.reset();
        corners.setFillType(Path.FillType.EVEN_ODD);
        corners.addRect(box,Path.Direction.CW);
        corners.addRoundRect(box,r,r,Path.Direction.CW);
    }

    @Override public void draw(Canvas canvas){
        canvas.drawPath(corners,mask);
        super.draw(canvas);
    }
}
