(() => {
  "use strict";
  const desk = document.getElementById("desk");
  const guide = document.getElementById("shortcuts-dialog");
  const guideButton = document.getElementById("shortcuts-open");
  if (!desk || !guide || !guideButton) return;

  const destinations = new Map([
    ["Digit1", "nav-documents"], ["Digit2", "nav-dashboard"],
    ["Digit3", "nav-recon"], ["Digit4", "nav-reports"],
  ]);
  let returnFocus = null;
  const visible = (el) => Boolean(el && el.getClientRects().length &&
    !el.closest("[hidden], .hidden, [inert]"));
  const editable = (el) => Boolean(el?.isContentEditable ||
    el?.closest?.("input, textarea, select, [role=textbox], [role=combobox]"));

  function openGuide() {
    if (!visible(desk) || guide.open) return false;
    returnFocus = document.activeElement;
    guide.showModal();
    return true;
  }

  guideButton.addEventListener("click", openGuide);
  guide.addEventListener("close", () => {
    if (visible(returnFocus)) returnFocus.focus();
    else if (visible(guideButton)) guideButton.focus();
    returnFocus = null;
  });

  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.isComposing || event.repeat ||
        event.altKey || event.metaKey || editable(event.target) || !visible(desk) ||
        document.querySelector("dialog[open], .modal:not(.hidden):not([hidden]), " +
          "#preview-pane:not(.hidden):not([hidden]), #profile-panel:not([hidden]), " +
          "#update-popup:not(.hidden):not([hidden])")) return;

    if (event.key === "F1" && !event.ctrlKey && !event.shiftKey) {
      if (openGuide()) event.preventDefault();
      return;
    }
    if (event.key === "/" && !event.ctrlKey && !event.shiftKey) {
      const search = document.getElementById("client-search");
      if (visible(search) && !search.disabled) {
        event.preventDefault();
        search.focus();
      }
      return;
    }
    if (!event.ctrlKey || !event.shiftKey) return;
    const id = destinations.get(event.code);
    if (!id) return;
    const nav = document.getElementById(id);
    if (!visible(nav) || nav.disabled) return;
    event.preventDefault();
    nav.focus();
    nav.click();
  }, true);
})();
