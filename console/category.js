function folderPicker(category, select, busy) {
  return A.createElement("div", {className:"folder-category", role:"group", "aria-label":"Catégorie"},
    A.createElement("span", null, "Catégorie"),
    ["routine", "recherche"].map(value =>
      A.createElement("button", {
        type:"button", key:value, disabled:busy, "aria-pressed":category===value,
        onClick:()=>select(value)
      }, value==="routine" ? "Routine" : "Recherche")
    )
  );
}

function folderLabel(item) {
  const name = item.category==="routine" ? "Routine" : item.category==="recherche" ? "Recherche" : "";
  return name ? A.createElement("span", {className:"folder-label"}, name) : null;
}
