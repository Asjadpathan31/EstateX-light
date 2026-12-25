import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import ScrollToTop from './components/ScrollToTop'
const Home = lazy(() => import('./pages/Home'))
const Login = lazy(() => import('./pages/Login'))
const Register = lazy(() => import('./pages/Register'))
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'))
const VerifyEmail = lazy(() => import('./pages/VerifyEmail'))
const ResetPassword = lazy(() => import('./pages/ResetPassword'))
const Properties = lazy(() => import('./pages/Properties'))
const Projects = lazy(() => import('./pages/Projects'))
const PropertyDetail = lazy(() => import('./pages/PropertyDetail'))
const AddProperty = lazy(() => import('./pages/AddProperty'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const AdminDashboard = lazy(() => import('./pages/AdminDashboard'))
const PartnerWithUs = lazy(() => import('./pages/PartnerWithUs'))
const PartnerSubmissionsAdmin = lazy(() => import('./pages/PartnerSubmissionsAdmin'))

function Loader() {
  return (
    <div style={{minHeight:'100vh',display:'flex',alignItems:'center',justifyContent:'center',background:'#f7f8fc'}}>
      <div style={{display:'flex',flexDirection:'column',alignItems:'center',gap:14}}>
        <div style={{width:44,height:44,borderRadius:'50%',border:'3px solid #e4e8f0',borderTopColor:'#d4a843',borderRightColor:'#d4a843',animation:'spin 0.8s linear infinite'}}/>
        <p style={{color:'#8694aa',fontFamily:'Plus Jakarta Sans',fontSize:'0.82rem',letterSpacing:'0.1em',textTransform:'uppercase'}}>Loading</p>
      </div>
      <style>{`@keyframes spin{to{transform:rotate(360deg)}}`}</style>
    </div>
  )
}

function Protected({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <Loader />
  return user ? children : <Navigate to="/login" replace />
}

function AdminProtected({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <Loader />
  return user?.role === 'admin' ? children : <Navigate to="/dashboard" replace />
}

function AppRoutes() {
  return (
    <>
      <ScrollToTop />
      <Navbar />
      <Suspense fallback={<Loader />}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/properties" element={<Properties />} />
        <Route path="/projects" element={<Projects />} />
        <Route path="/properties/:id" element={<PropertyDetail />} />
        <Route path="/partner-with-us" element={<PartnerWithUs />} />
        <Route path="/add-property" element={<Protected><AddProperty /></Protected>} />
        <Route path="/edit-property/:id" element={<Protected><AddProperty /></Protected>} />
        <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
        <Route path="/admin" element={<Protected><AdminProtected><AdminDashboard /></AdminProtected></Protected>} />
        <Route path="/admin/partner-submissions" element={<Protected><AdminProtected><PartnerSubmissionsAdmin /></AdminProtected></Protected>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </Suspense>
      <Footer />
    </>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  )
}
