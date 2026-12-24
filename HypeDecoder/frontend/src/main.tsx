import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans";
import "@fontsource/playfair-display/latin-500.css";
import "@fontsource/playfair-display/latin-500-italic.css";
import "./style.css";
import Dashboard from "./Dashboard";

createRoot(document.getElementById("root")!).render(<Dashboard />);
import "./dashboard.css";

import "@fontsource/playfair-display/cyrillic-500.css";
import "@fontsource/playfair-display/cyrillic-500-italic.css";
import "./languages.css";
