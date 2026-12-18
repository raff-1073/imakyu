// 駅時刻表（事前生成ページ用）：平日／休日タブ・上り下り切替・次の発車ハイライト
// 時刻タップは列車情報ページ（../train.html）への通常リンク遷移
"use strict";
(function () {
  var tabs = document.querySelectorAll(".tt-tab:not(.tt-dir-tab)");
  var days = document.querySelectorAll(".tt-day");
  function isHoliday(d) {
    var dow = d.getDay();
    if (dow === 0 || dow === 6) return true;
    var y = d.getFullYear(), m = d.getMonth() + 1, day = d.getDate();
    var nthMon = function (mm, n) {
      var w = new Date(y, mm - 1, 1).getDay();
      return 1 + ((8 - w) % 7) + (n - 1) * 7;
    };
    var fixed = ["1/1", "2/11", "2/23", "4/29", "5/3", "5/4", "5/5", "8/11", "11/3", "11/23"];
    if (fixed.indexOf(m + "/" + day) >= 0) return true;
    if ((m === 1 && day === nthMon(1, 2)) || (m === 7 && day === nthMon(7, 3)) ||
        (m === 9 && day === nthMon(9, 3)) || (m === 10 && day === nthMon(10, 2))) return true;
    if (m === 3 && day === Math.floor(20.8431 + 0.242194 * (y - 1980)) - Math.floor((y - 1980) / 4)) return true;
    if (m === 9 && day === Math.floor(23.2488 + 0.242194 * (y - 1980)) - Math.floor((y - 1980) / 4)) return true;
    return false;
  }
  function selectDay(label) {
    tabs.forEach(function (t) { t.classList.toggle("selected", t.dataset.day === label); });
    days.forEach(function (s) { s.hidden = s.dataset.day !== label; });
    highlight();
  }
  tabs.forEach(function (t) {
    t.addEventListener("click", function () { selectDay(t.dataset.day); });
  });
  if (tabs.length) selectDay(isHoliday(new Date()) ? "休日" : "平日");

  // 上り／下り切替
  var dirTabs = document.querySelectorAll(".tt-dir-tab");
  function selectDir(dir) {
    dirTabs.forEach(function (t) {
      t.classList.toggle("selected", t.dataset.dir === dir);
    });
    document.querySelectorAll(".tt-dir").forEach(function (s) {
      s.hidden = s.dataset.dir !== dir;
    });
    highlight();
  }
  dirTabs.forEach(function (t) {
    t.addEventListener("click", function () { selectDir(t.dataset.dir); });
  });

  function highlight() {
    var now = new Date();
    var nowMin = now.getHours() * 60 + now.getMinutes();
    if (nowMin < 240) nowMin += 1440;
    document.querySelectorAll(".tt-day:not([hidden]) .tt-dir:not([hidden]) .board").forEach(function (board) {
      var mins = board.querySelectorAll(".b-min");
      var nextFound = false;
      mins.forEach(function (el) {
        var m = parseInt(el.dataset.min, 10);
        el.classList.remove("next", "past");
        if (m < nowMin) el.classList.add("past");
        else if (!nextFound) { el.classList.add("next"); nextFound = true; }
      });
    });
  }
  highlight();
})();
