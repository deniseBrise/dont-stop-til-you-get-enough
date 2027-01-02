// Small helpers of the frame. Everything that is computed stays in Python.
window.dash_clientside = window.dash_clientside || {};
window.dash_clientside.frame = {
  // Scroll to the part of the page that the address names.
  follow: function (path, hash) {
    if (hash) {
      window.setTimeout(function () {
        const target = document.getElementById(decodeURIComponent(hash.slice(1)));
        if (target) target.scrollIntoView();
      }, 50);
    }
    return path || "/";
  },
};

// Say what a slider changes, and the amount of its notch instead of its rank.
(function () {
  function name(thumb) {
    const box = thumb.closest("[data-notches]");
    if (!box) return;
    const notches = JSON.parse(box.dataset.notches);
    const text = notches[Number(thumb.getAttribute("aria-valuenow"))];
    if (text && thumb.getAttribute("aria-valuetext") !== text) {
      thumb.setAttribute("aria-valuetext", text);
    }
    const place = Array.from(box.querySelectorAll("[role=slider]")).indexOf(thumb);
    const label = JSON.parse(box.dataset.names)[place];
    if (label && thumb.getAttribute("aria-label") !== label) {
      thumb.setAttribute("aria-label", label);
    }
  }
  new MutationObserver(function () {
    document.querySelectorAll("[data-notches] [role=slider]").forEach(name);
  }).observe(document.documentElement, {
    subtree: true,
    childList: true,
    attributeFilter: ["aria-valuenow"],
  });
})();

// Ask a table for its rows again when they are not those of `stamp`, or when a mention
// that takes longer to find has just been `found`.
window.dash_clientside.frame.refresh = function (stamp, shown, found, id) {
  const table = document.getElementById(id);
  // The first rows are on their way: they are already the right ones.
  if (!table || !shown) return window.dash_clientside.no_update;
  // Both can come in a single call: what was already asked for is kept with the table.
  const late = stamp && shown[0] !== stamp && table.dataset.stamp !== stamp;
  const more = found && table.dataset.found !== String(found);
  if (late || more) {
    table.dataset.stamp = stamp;
    table.dataset.found = found;
    window.dash_ag_grid.getApi(id).refreshInfiniteCache();
  }
  return window.dash_clientside.no_update;
};

// Start a table again from its first row, after a filter that is above it has changed.
window.dash_clientside.frame.restart = function (...values) {
  const id = values[values.length - 1];
  const api = document.getElementById(id) && window.dash_ag_grid.getApi(id);
  if (api) {
    window.dash_clientside.set_props("data-busy", { className: "busy on" });
    api.ensureIndexVisible(0);
    api.purgeInfiniteCache();
  }
  return window.dash_clientside.no_update;
};

// Show the chosen columns, and tell Python when the user moves one.
window.dash_clientside.frame.columns = function (shown, id) {
  window.dash_ag_grid.getApiAsync(id).then(function (api) {
    const every = api.getColumns().map((column) => column.getColId());
    api.setColumnsVisible(shown, true);
    api.setColumnsVisible(every.filter((name) => !shown.includes(name)), false);
    if (api.watched) return;
    api.watched = true;
    ["sortChanged", "filterChanged"].forEach(function (change) {
      api.addEventListener(change, function () {
        window.dash_clientside.set_props("data-busy", { className: "busy on" });
      });
    });
    api.addEventListener("columnMoved", function (event) {
      if (!event.finished) return;
      const order = api.getAllGridColumns().map((column) => column.getColId());
      window.dash_clientside.set_props("data-order", { data: order });
    });
  });
  return window.dash_clientside.no_update;
};

// Stop saying that the table is being sorted, unless these lines answer an older question.
window.dash_clientside.frame.settle = function (shown, boxes, models, id) {
  const api = document.getElementById(id) && window.dash_ag_grid.getApi(id);
  if (!shown || !api) return window.dash_clientside.no_update;
  const sort = api.getColumnState().filter((column) => column.sort);
  sort.sort((one, other) => one.sortIndex - other.sortIndex);
  const now = [sort.map((column) => [column.colId, column.sort]), api.getFilterModel()];
  const same = JSON.stringify([...now, boxes, models]) === JSON.stringify(shown);
  return same ? "busy" : window.dash_clientside.no_update;
};
