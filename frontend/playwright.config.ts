import {defineConfig} from "@playwright/test"
export default defineConfig({timeout:150000,workers:1,expect:{timeout:20000},
 use:{baseURL:process.env.TWIGGY_WEB_URL||"http://127.0.0.1:5173",channel:"chrome",viewport:{width:1360,height:900},screenshot:"only-on-failure"}})
