// Small helpers used by the Home and process screens.

const $ = (id) => document.getElementById(id);

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key in node) node[key] = value; else node.setAttribute(key, value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

let toastTimer;
function toast(message, undo) {
  clearTimeout(toastTimer);
  $("toast").replaceChildren(message, ...(undo ? [el("button", { className: "quiet", type: "button", onclick: undo }, "Wapas lao")] : []));
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 5000);
}
