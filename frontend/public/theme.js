// Applies the saved theme before the page is drawn, so a dark page does not flash white first.
// A file of its own because the content security policy does not allow inline scripts.
;(function () {
  var saved = null
  try {
    saved = localStorage.getItem("theme")
  } catch {
    // storage can be blocked; the system setting is used then
  }
  var dark = saved ? saved === "dark" : matchMedia("(prefers-color-scheme: dark)").matches
  document.documentElement.classList.toggle("dark", dark)
})()
