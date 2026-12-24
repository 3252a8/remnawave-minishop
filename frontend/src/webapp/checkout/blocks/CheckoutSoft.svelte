<script lang="ts">
  // The same object a little out of focus, for the edge of a stage. It is drawn once,
  // smaller than it is shown, and the browser stretches it: a blur that costs nothing
  // while it moves.
  let { image }: { image: HTMLImageElement } = $props();

  const SIDE = 84;

  function soften(canvas: HTMLCanvasElement) {
    let gone = false;
    // Drawn at once, the file would be unpacked while the window is opening.
    void image
      .decode()
      .catch(() => {})
      .then(() => gone || draw(canvas));
    return () => {
      gone = true;
    };
  }

  function draw(canvas: HTMLCanvasElement) {
    const { naturalWidth: wide, naturalHeight: high } = image;
    const scale = SIDE / Math.max(wide, high, 1);
    canvas.width = Math.max(1, Math.round((wide || SIDE) * scale));
    canvas.height = Math.max(1, Math.round((high || SIDE) * scale));
    const context = canvas.getContext("2d");
    if (!context) return;
    context.imageSmoothingQuality = "high";
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
  }
</script>

<canvas class="co-soft" {@attach soften}></canvas>
