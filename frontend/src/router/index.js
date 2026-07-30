import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'start', component: () => import('../views/StartView.vue') },
  { path: '/interview/:sessionId', name: 'interview', component: () => import('../views/InterviewView.vue') },
  { path: '/report/:sessionId', name: 'report', component: () => import('../views/ReportView.vue') },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
