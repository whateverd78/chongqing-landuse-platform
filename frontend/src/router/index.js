import { createRouter, createWebHistory } from 'vue-router'
import MainLayout from '../layout/MainLayout.vue'

// 五大功能模块路由，默认重定向到「一张图浏览」/map
const routes = [
  {
    path: '/',
    component: MainLayout,
    redirect: '/map',
    children: [
      {
        path: 'map',
        name: 'OneMap',
        component: () => import('../views/OneMapView.vue'),
        meta: { title: '一张图浏览' }
      },
      {
        path: 'district',
        name: 'District',
        component: () => import('../views/DistrictView.vue'),
        meta: { title: '区县专题地图' }
      },
      {
        path: 'change',
        name: 'ChangeMonitor',
        component: () => import('../views/ChangeMonitorView.vue'),
        meta: { title: '变化监测与特征分析' }
      },
      {
        path: 'stats',
        name: 'Stats',
        component: () => import('../views/StatsView.vue'),
        meta: { title: '专题统计与图表' }
      },
      {
        path: 'simulation',
        name: 'Simulation',
        component: () => import('../views/SimulationView.vue'),
        meta: { title: '多情景模拟可视化' }
      },
      {
        path: 'admin',
        name: 'Admin',
        component: () => import('../views/AdminView.vue'),
        meta: { title: '后台数据管理' }
      }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/map' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
