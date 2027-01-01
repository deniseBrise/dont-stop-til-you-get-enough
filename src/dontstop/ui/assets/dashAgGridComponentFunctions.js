// Cells of the tables that are drawn instead of being written.
window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {};

// A return above a scale shared by every row: its margin, the yardstick and 1 €.
window.dashAgGridComponentFunctions.Scale = function (props) {
  const scale = props.data && props.data.scale;
  if (!scale) return "…";
  const at = (share) => `${Math.max(0, Math.min(100, share)).toFixed(2)}%`;
  const part = (name, style) => React.createElement("i", { key: name, className: name, style });
  const parts = [part("axis", {}), part("yardstick", { left: at(scale.yardstick) })];
  parts.push(part("one", { left: at(scale.one) }));
  if (scale.low !== null) {
    parts.push(part("band", { left: at(scale.low), right: at(100 - scale.high) }));
  }
  parts.push(part("dot", { left: at(scale.value) }));
  const drawn = { key: "scale", className: "scale", role: "img", "aria-label": scale.text };
  return React.createElement("span", { className: "two-lines" }, [
    React.createElement("span", { key: "value" }, props.value),
    props.data.lost && React.createElement("small", { key: "lost" }, props.data.lost),
    React.createElement("span", { ...drawn, title: scale.text }, parts),
  ]);
};

// A name on two lines.
window.dashAgGridComponentFunctions.Name = function (props) {
  const row = props.data;
  if (!row) return "…";
  return React.createElement("span", { className: "two-lines" }, [
    React.createElement("strong", { key: "name" }, props.value),
    React.createElement("small", { key: "about" }, row.about),
  ]);
};
