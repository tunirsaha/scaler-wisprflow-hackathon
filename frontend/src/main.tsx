import { createRoot } from 'react-dom/client'
import '@fontsource-variable/plus-jakarta-sans'
import '@fontsource-variable/dm-sans'
import '@fontsource/dm-serif-display/400-italic.css'
import '@fontsource-variable/noto-sans-devanagari'
import '@fontsource-variable/noto-sans-bengali'
import App from './App'
import './styles.css'

createRoot(document.getElementById('root')!).render(<App />)
