// Button neben einem Befehl: kopiert den Text davor
for (const knopf of document.querySelectorAll(".kopieren")) {
  knopf.onclick = async () => {
    const code = knopf.previousElementSibling;
    try {
      await navigator.clipboard.writeText(code.textContent);
      knopf.textContent = "Kopiert";
    } catch {
      getSelection().selectAllChildren(code);
      knopf.textContent = "Strg + C";
    }
    setTimeout(() => { knopf.textContent = "Kopieren"; }, 2000);
  };
}
