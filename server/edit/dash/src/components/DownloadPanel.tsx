import { useState, useEffect } from 'react';
import { Download, File, FileCode, Loader2, RefreshCw, FolderOpen } from 'lucide-react';

interface GeneratedFile {
  filename: string;
  type: 'xml' | 'jsx';
  size_bytes: number;
  created_at: string;
}

export default function DownloadPanel() {
  const [files, setFiles] = useState<GeneratedFile[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadFiles = async () => {
    try {
      setIsLoading(true);
      setError(null);

      // Try to fetch from API, fallback to empty list
      const response = await fetch('/api/files/list');
      if (response.ok) {
        const data = await response.json();
        setFiles(data.files || []);
      } else if (response.status === 404) {
        // Endpoint not implemented yet
        setFiles([]);
      } else {
        throw new Error('Failed to load files');
      }
    } catch (err) {
      // If API not available, show empty state
      setFiles([]);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadFiles();
  }, []);

  const formatSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const formatDate = (dateStr: string): string => {
    try {
      return new Date(dateStr).toLocaleString('fr-FR');
    } catch {
      return dateStr;
    }
  };

  const getDownloadUrl = (file: GeneratedFile): string => {
    return `/api/${file.type}/download/${encodeURIComponent(file.filename)}`;
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-ogmit-accent" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold mb-2">Fichiers générés</h2>
          <p className="text-gray-400">
            Historique des fichiers XML et JSX générés
          </p>
        </div>
        <button
          onClick={loadFiles}
          disabled={isLoading}
          className="p-2 text-gray-400 hover:text-white transition-colors"
        >
          <RefreshCw className={`w-5 h-5 ${isLoading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {error && (
        <div className="bg-red-500/20 border border-red-500/50 rounded-xl p-4 text-red-200">
          {error}
        </div>
      )}

      {files.length === 0 ? (
        <div className="bg-white/5 rounded-xl p-12 text-center">
          <FolderOpen className="w-12 h-12 text-gray-500 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-gray-300 mb-2">Aucun fichier</h3>
          <p className="text-gray-500">
            Les fichiers générés apparaîtront ici
          </p>
        </div>
      ) : (
        <div className="bg-white/5 rounded-xl overflow-hidden">
          <table className="w-full">
            <thead>
              <tr className="border-b border-white/10">
                <th className="px-6 py-3 text-left text-sm font-medium text-gray-400">Fichier</th>
                <th className="px-6 py-3 text-left text-sm font-medium text-gray-400">Type</th>
                <th className="px-6 py-3 text-left text-sm font-medium text-gray-400">Taille</th>
                <th className="px-6 py-3 text-left text-sm font-medium text-gray-400">Créé le</th>
                <th className="px-6 py-3 text-right text-sm font-medium text-gray-400">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {files.map((file) => (
                <tr key={file.filename} className="hover:bg-white/5">
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-3">
                      {file.type === 'xml' ? (
                        <File className="w-5 h-5 text-blue-400" />
                      ) : (
                        <FileCode className="w-5 h-5 text-purple-400" />
                      )}
                      <span className="font-medium">{file.filename}</span>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <span className={`px-2 py-1 rounded text-xs font-medium ${
                      file.type === 'xml'
                        ? 'bg-blue-500/20 text-blue-300'
                        : 'bg-purple-500/20 text-purple-300'
                    }`}>
                      {file.type.toUpperCase()}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-gray-400">
                    {formatSize(file.size_bytes)}
                  </td>
                  <td className="px-6 py-4 text-gray-400">
                    {formatDate(file.created_at)}
                  </td>
                  <td className="px-6 py-4 text-right">
                    <a
                      href={getDownloadUrl(file)}
                      download
                      className="inline-flex items-center gap-1 px-3 py-1 bg-ogmit-accent/20 hover:bg-ogmit-accent/40 text-ogmit-accent rounded transition-colors"
                    >
                      <Download className="w-4 h-4" />
                      Télécharger
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Usage instructions */}
      <div className="bg-blue-500/10 border border-blue-500/30 rounded-xl p-6">
        <h3 className="font-semibold mb-3 text-blue-200">Utilisation</h3>
        <ol className="space-y-2 text-sm text-gray-300 list-decimal list-inside">
          <li>Générez un fichier XML depuis l'onglet "Projet XML"</li>
          <li>Importez le XML dans Premiere Pro (File → Import)</li>
          <li>Générez un script JSX depuis l'onglet "Scripts JSX"</li>
          <li>Exécutez le JSX dans Premiere (File → Scripts → Run Script...)</li>
        </ol>
      </div>
    </div>
  );
}
