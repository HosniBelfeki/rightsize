// RightSize site: copy buttons, tabs, scroll reveal and table-of-contents highlighting.
(function () {
  "use strict";
  document.documentElement.classList.remove("no-js");

  // Copy buttons: copy the text of the <pre> inside the same .code block, without output lines.
  document.querySelectorAll(".code .copy").forEach(function (button) {
    button.addEventListener("click", function () {
      var pre = button.closest(".code").querySelector("pre");
      var clone = pre.cloneNode(true);
      clone.querySelectorAll(".out").forEach(function (node) {
        node.remove();
      });
      var text = clone.textContent.replace(/\n{3,}/g, "\n\n").trim();
      var done = function () {
        var label = button.textContent;
        button.textContent = "Copied";
        setTimeout(function () {
          button.textContent = label;
        }, 1400);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      }
    });
  });

  // Tabs (keyboard: left and right arrows).
  document.querySelectorAll(".tabs").forEach(function (tabs) {
    var buttons = Array.prototype.slice.call(tabs.querySelectorAll('[role="tab"]'));
    var select = function (target) {
      buttons.forEach(function (b) {
        var on = b === target;
        b.setAttribute("aria-selected", on ? "true" : "false");
        b.tabIndex = on ? 0 : -1;
        document.getElementById(b.getAttribute("aria-controls")).hidden = !on;
      });
    };
    buttons.forEach(function (b, i) {
      b.addEventListener("click", function () {
        select(b);
      });
      b.addEventListener("keydown", function (e) {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          var next = buttons[(i + (e.key === "ArrowRight" ? 1 : buttons.length - 1)) % buttons.length];
          select(next);
          next.focus();
        }
      });
    });
  });

  // Reveal sections as they scroll into view.
  var reveal = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            io.unobserve(entry.target);
          }
        });
      },
      { rootMargin: "0px 0px -10% 0px" }
    );
    reveal.forEach(function (el) {
      io.observe(el);
    });
  } else {
    reveal.forEach(function (el) {
      el.classList.add("in");
    });
  }

  // Highlight the current section in the guide's table of contents.
  var tocLinks = document.querySelectorAll(".toc a");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var byId = {};
    tocLinks.forEach(function (a) {
      byId[a.getAttribute("href").slice(1)] = a;
    });
    var spy = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting && byId[entry.target.id]) {
            tocLinks.forEach(function (a) {
              a.classList.remove("active");
            });
            byId[entry.target.id].classList.add("active");
          }
        });
      },
      { rootMargin: "-20% 0px -70% 0px" }
    );
    Object.keys(byId).forEach(function (id) {
      var section = document.getElementById(id);
      if (section) spy.observe(section);
    });
  }
})();
