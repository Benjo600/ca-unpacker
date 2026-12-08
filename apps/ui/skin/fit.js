/* Fit the 1440x960 comp to whatever window it is opened in, without changing
   the composition: the stage is designed at 1440 and scaled down, never reflowed. */
(function () {
  function fit() {
    var stage = document.querySelector(".stage");
    if (!stage) return;
    var pad = 16;
    var scale = Math.min(1, (window.innerWidth - pad * 2) / 1440);
    var offset = Math.max(0, (window.innerWidth - 1440 * scale) / 2);
    stage.style.transformOrigin = "top left";
    stage.style.transform = "translateX(" + offset + "px) scale(" + scale + ")";
    stage.style.margin = "0";
    document.body.style.height = 960 * scale + pad * 2 + "px";
    document.body.style.overflowX = "hidden";
  }
  window.addEventListener("resize", fit);
  document.addEventListener("DOMContentLoaded", fit);
  fit();
})();
