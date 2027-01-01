import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Shield, Cpu } from 'lucide-react';
import { modelApi } from '../services/api';
import { useStore } from '../store';
import toast from 'react-hot-toast';

export default function AdminPage() {
  const { user } = useStore();
  const [modelInfo, setModelInfo] = useState<any>(null);

  useEffect(() => {
    if (user?.role !== 'admin') return;
    modelApi.info()
      .then(({ data }) => setModelInfo(data))
      .catch(() => toast.error('Failed to load model details'));
  }, [user]);

  if (user?.role !== 'admin') {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4">
        <Shield className="w-12 h-12 text-gray-600" />
        <p className="text-gray-500 font-medium">Admin access required</p>
        <p className="text-gray-600 text-sm">Your account role: {user?.role || 'user'}</p>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <div className="flex items-center gap-3 mb-8">
          <div className="w-10 h-10 bg-amber-500/20 rounded-xl border border-amber-500/30 flex items-center justify-center">
            <Shield className="w-5 h-5 text-amber-400" />
          </div>
          <div>
            <h1 className="text-3xl font-black text-white">Admin Panel</h1>
            <p className="text-gray-400 text-sm mt-0.5">Model in service</p>
          </div>
        </div>

        {modelInfo && (
          <div className="glass p-6 mb-6 border border-primary-500/20">
            <h2 className="font-bold text-white flex items-center gap-2 mb-4">
              <Cpu className="w-4 h-4 text-primary-400" />
              Current Model
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                { label: 'Version', value: modelInfo.version },
                { label: 'Field test accuracy', value: modelInfo.accuracy_field ? `${(modelInfo.accuracy_field * 100).toFixed(1)}%` : '—' },
                { label: 'Field test photos', value: modelInfo.field_test_images ?? '—' },
                { label: 'Total Scans', value: modelInfo.total_scans },
              ].map(({ label, value }) => (
                <div key={label} className="bg-white/5 rounded-xl p-3">
                  <div className="text-xs text-gray-500 mb-1">{label}</div>
                  <div className="font-bold text-white text-sm">{value}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        <p className="text-sm text-gray-400">
          New models are released by updating the repository and redeploying, so that a restart never loses them.
        </p>
      </motion.div>
    </div>
  );
}
