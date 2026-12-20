/* Runs before the page is drawn. The browser marks private windows itself; the address is the spare key. */
"use strict";
if (location.search == "?private") document.documentElement.setAttribute("private", "");
if (document.documentElement.hasAttribute("private")) document.title = "Private window";
