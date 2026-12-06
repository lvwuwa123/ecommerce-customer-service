import { createRouter, createWebHistory } from 'vue-router'
import ChatPage from '@/views/ChatPage.vue'
import Dashboard from '@/views/Dashboard.vue'
import ConsolePage from '@/views/ConsolePage.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'chat', component: ChatPage },
    { path: '/dashboard', name: 'dashboard', component: Dashboard },
    { path: '/console', name: 'console', component: ConsolePage },
  ],
})

export default router
