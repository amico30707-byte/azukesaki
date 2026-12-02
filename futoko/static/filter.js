/* 京都府の一覧：市町村でしぼりこむ（JavaScript が使えないときは、全部がそのまま見えます） */
(function () {
  var form = document.getElementById("city-filter");
  var select = document.getElementById("city-select");
  if (!form || !select) return;
  form.hidden = false;
  var count = document.getElementById("filter-count");
  var groups = Array.prototype.slice.call(document.querySelectorAll(".kind-group"));

  function match(li, v) {
    if (!v) return true;
    var muni = li.getAttribute("data-muni");
    var ward = li.getAttribute("data-ward");
    if (muni === "all") return true;
    if (v === muni) return true;
    if (v === ward) return true;
    /* 区をえらんだときは、京都市の全体が対象のところも出す */
    return v.indexOf(muni) === 0 && !ward;
  }

  function apply() {
    var v = select.value;
    var total = 0;
    groups.forEach(function (g) {
      var n = 0;
      Array.prototype.forEach.call(g.querySelectorAll(".place-list > li"), function (li) {
        var ok = match(li, v);
        li.hidden = !ok;
        if (ok) n++;
      });
      total += n;
      var num = g.querySelector(".kind-count");
      if (num) num.textContent = n + "件";
      var chip = document.querySelector('.chips a[href="#' + g.id + '"] .chip-count');
      if (chip) chip.textContent = n + "件";
      var empty = g.querySelector(".kind-empty");
      if (empty) empty.hidden = n !== 0;
    });
    if (count) {
      count.textContent = v ? v + "でしぼりこみ中：" + total + "件（京都府の全体が対象の窓口もふくみます）" : "すべての市町村：" + total + "件";
    }
    try {
      var url = new URL(window.location.href);
      if (v) url.searchParams.set("city", v); else url.searchParams.delete("city");
      history.replaceState(null, "", url.pathname + url.search + url.hash);
    } catch (e) {}
  }

  try {
    var q = new URL(window.location.href).searchParams.get("city");
    if (q) {
      for (var i = 0; i < select.options.length; i++) {
        if (select.options[i].value === q) { select.value = q; break; }
      }
    }
  } catch (e) {}
  select.addEventListener("change", apply);
  form.addEventListener("submit", function (ev) { ev.preventDefault(); apply(); });
  var reset = document.getElementById("city-reset");
  if (reset) reset.addEventListener("click", function () { select.value = ""; apply(); select.focus(); });
  apply();
})();
