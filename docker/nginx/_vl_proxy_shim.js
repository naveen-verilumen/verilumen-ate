(function () {
  var script = document.currentScript;
  var prefix = (script && script.getAttribute("data-prefix")) || "";
  if (!prefix) return;
  if (prefix.endsWith("/")) prefix = prefix.slice(0, -1);

  function rewrite(url) {
    if (typeof url !== "string") return url;
    if (
      url.startsWith("/") &&
      !url.startsWith("//") &&
      url !== "/_vl_proxy_shim.js" &&
      url !== prefix &&
      !url.startsWith(prefix + "/")
    ) {
      return prefix + url;
    }
    return url;
  }

  // Patch fetch()
  var origFetch = window.fetch;
  if (origFetch) {
    window.fetch = function (input, init) {
      if (typeof input === "string") {
        input = rewrite(input);
      } else if (typeof Request !== "undefined" && input instanceof Request) {
        try {
          var parsed = new URL(input.url, window.location.origin);
          if (parsed.origin === window.location.origin) {
            var nextPath = rewrite(parsed.pathname);
            if (nextPath !== parsed.pathname) {
              input = new Request(nextPath + parsed.search + parsed.hash, input);
            }
          }
        } catch (_e) {}
      }
      return origFetch.call(this, input, init);
    };
  }

  // Patch XMLHttpRequest (used by axios in Retest AI)
  if (typeof XMLHttpRequest !== "undefined") {
    var origOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (method, url) {
      if (typeof url === "string") {
        arguments[1] = rewrite(url);
      }
      return origOpen.apply(this, arguments);
    };
  }

  // Patch EventSource if used
  if (typeof EventSource !== "undefined") {
    var OrigES = window.EventSource;
    window.EventSource = function (url, opts) {
      return new OrigES(rewrite(url), opts);
    };
    window.EventSource.prototype = OrigES.prototype;
  }

  // Patch window.open
  var origWinOpen = window.open;
  if (origWinOpen) {
    window.open = function (url, target, features) {
      return origWinOpen.call(this, rewrite(url), target, features);
    };
  }

  // Rewrite dynamically rendered <a href="/..."> and <img src="/..."> (e.g. report downloads)
  function fixAttr(el, attr) {
    var val = el.getAttribute && el.getAttribute(attr);
    if (val) {
      var next = rewrite(val);
      if (next !== val) el.setAttribute(attr, next);
    }
  }

  document.addEventListener(
    "click",
    function (ev) {
      var target = ev.target;
      while (target && target !== document) {
        if (target.tagName === "A") {
          fixAttr(target, "href");
          break;
        }
        target = target.parentNode;
      }
    },
    true
  );

  if (typeof MutationObserver !== "undefined") {
    var observer = new MutationObserver(function (mutations) {
      for (var i = 0; i < mutations.length; i++) {
        var m = mutations[i];
        if (m.type === "attributes" && m.target) {
          fixAttr(m.target, m.attributeName);
        } else if (m.addedNodes) {
          for (var j = 0; j < m.addedNodes.length; j++) {
            var n = m.addedNodes[j];
            if (n && n.nodeType === 1) {
              fixAttr(n, "src");
              fixAttr(n, "href");
              if (n.querySelectorAll) {
                var children = n.querySelectorAll("[src^='/'],[href^='/']");
                for (var k = 0; k < children.length; k++) {
                  fixAttr(children[k], "src");
                  fixAttr(children[k], "href");
                }
              }
            }
          }
        }
      }
    });
    observer.observe(document.documentElement, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["src", "href"],
    });
  }
})();
