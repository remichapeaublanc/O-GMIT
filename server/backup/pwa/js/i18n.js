/**
 * O-GMIT PWA - Internationalisation (i18n)
 * Module: i18n.js
 * v13.5.1: Fix click handler + position gauche
 */

const I18N = {
    currentLang: 'fr',

    translations: {
        // ============================================================
        // FRANCAIS (langue par defaut)
        // ============================================================
        fr: {
            // --- Labels formulaire ---
            'form.name': 'Nom du cadreur',
            'form.name.placeholder': 'Votre nom',
            'form.number': 'N° de course',
            'form.number.placeholder': 'Ex: 42',
            'form.camera': 'Camera',
            'form.camera.placeholder': 'Nom de la camera',
            'form.camera.loading': '-- Chargement... --',
            'form.camera.select': '-- Selectionnez --',
            'form.camera.other': '+ Autre...',
            'form.date': 'Date de tournage',

            // --- Résumé config ---
            'summary.name': 'Nom',
            'summary.number': 'N°',
            'summary.camera': 'Camera',
            'summary.date': 'Date',

            // --- Boutons mode import ---
            'btn.folder': 'Carte complete',
            'btn.files': 'Fichiers',

            // --- Boutons actions ---
            'btn.back': 'Retour',
            'btn.clear': 'Vider la liste',
            'btn.start': 'Demarrer l\'upload',
            'btn.pause': 'Pause',
            'btn.resume': 'Reprendre',
            'btn.cancel': 'Annuler',
            'btn.repair': 'Reparer',
            'btn.abandon': 'Abandonner',
            'btn.newUpload': 'Nouvel upload',
            'btn.ok': 'OK',
            'btn.continue': 'Continuer quand meme',
            'btn.newCopy': 'Nouvelle copie',
            'btn.copyAll': 'Tout recopier',
            'btn.newFiles': '{count} nouveaux',
            'btn.restart': 'Recommencer',

            // --- Modales de decision ---
            'modal.exactMatch.title': 'Fichiers deja importes',
            'modal.exactMatch.message': 'Ces {count} fichiers ont deja ete transferes.',
            'modal.partialMatch.title': 'Fichiers existants detectes',
            'modal.partialMatch.message': '{existing} fichiers deja copies, {new} nouveaux.',
            'modal.resumable.title': 'Transfert interrompu',
            'modal.resumable.message': 'Un transfert precedent ({progress}%) peut etre repris.',

            // --- Titres sections ---
            'section.transfer': 'Transfert en cours',
            'section.complete': 'Transfert termine',
            'section.error': 'Erreur de verification',
            'section.folderSelect': 'Selection de la carte',
            'section.filesSelect': 'Selection des fichiers',

            // --- Stats progression ---
            'stats.files': 'Fichiers',
            'stats.speed': 'Vitesse',
            'stats.eta': 'Temps restant',
            'stats.currentFile': 'Fichier en cours:',

            // --- Drop zone ---
            'drop.folder': 'Glissez votre dossier ici',
            'drop.files': 'Glissez vos fichiers ici',
            'drop.hintFolder': 'ou cliquez pour selectionner un dossier',
            'drop.hintFiles': 'ou cliquez pour selectionner des fichiers',

            // --- Wake Lock ---
            'wakelock.enabled': 'Veille bloquee',
            'wakelock.disabled': 'Veille autorisee',
            'wakelock.hint': 'Consomme plus de batterie',

            // --- Messages complete ---
            'complete.verified': 'Tous les fichiers ont ete verifies et certifies sans corruption',
            'complete.summary': '{count} fichiers transferes ({size})',

            // --- v13.6.0: Collecte email invite ---
            'email.prompt': 'Recevoir les rushs apres l\'evenement ?',
            'email.register': 'Renseigner mon email',
            'email.placeholder': 'votre@email.com',
            'email.submit': 'Envoyer',
            'email.success': 'Email enregistre ! Vous recevrez un lien de telechargement.',
            'email.error.empty': 'Veuillez entrer votre email',
            'email.error.invalid': 'Format d\'email invalide',
            'email.error.server': 'Erreur serveur, reessayez plus tard',
            'email.error.network': 'Erreur reseau, verifiez votre connexion',
            'email.error.missing': 'Parametres manquants',

            // --- Messages corrupted ---
            'corrupted.message': 'Certains fichiers n\'ont pas ete transferes correctement.',
            'corrupted.repairInfo': 'La carte source doit etre inseree pour reparer les fichiers.',

            // --- Modal Firefox ---
            'firefox.title': 'Navigateur non recommande',
            'firefox.message': 'Firefox sur Android peut planter lors de la selection de dossiers volumineux.',
            'firefox.recommend': 'Nous recommandons Chrome ou Safari pour une meilleure experience.',

            // --- Modal decisions ---
            'modal.title': 'Choix requis',
            'modal.existing': 'deja copies',
            'modal.new': 'nouveaux',
            'modal.attention': 'Attention',

            // --- Loading ---
            'loading.config': 'Chargement de la configuration...',
            'loading.default': 'Chargement...',

            // --- Status messages (showStatus) ---
            'status.error.reload': 'Erreur: {message}. Rechargez la page.',
            'status.error.guestDisabled': 'Mode invite non active. Contactez l\'administrateur.',
            'status.error.guestToken': 'Erreur: token invite non configure',
            'status.error.enterName': 'Veuillez entrer votre nom',
            'status.error.enterNumber': 'Veuillez entrer votre numero de course',
            'status.error.invalidName': 'Nom ou numero invalide',
            'status.error.selectCamera': 'Veuillez selectionner une camera',
            'status.error.selectDate': 'Veuillez selectionner une date de tournage',
            'status.error.noFile': 'Aucun fichier valide trouve',
            'status.error.noFileSelected': 'Aucun fichier selectionne',
            'status.error.noFileValid': 'Aucun fichier valide trouve (fichiers systeme filtres)',
            'status.error.uploadInProgress': 'Un upload est deja en cours',
            'status.error.noUpload': 'Erreur: pas d\'upload en cours',
            'status.error.connection': 'Erreur de connexion au serveur',
            'status.error.tokenInvalid': 'Token invalide ou expire',
            'status.error.serverError': 'Erreur serveur: {status}',
            'status.error.serverNotFound': 'Serveur non trouve. Verifiez votre connexion.',
            'status.error.generic': 'Erreur: {message}',
            'status.error.resumeImpossible': 'Impossible de reprendre le transfert: {message}',
            'status.error.resumeReason': 'Impossible de reprendre: {reason}',
            'status.error.repairImpossible': 'Repair impossible: {message}',
            'status.error.noCorrupted': 'Aucun fichier corrompu a reparer',
            'status.error.sourceUnavailable': 'Les fichiers source ne sont plus disponibles. Veuillez re-selectionner la carte.',
            'status.error.reselectCard': 'Veuillez re-selectionner la carte source pour reparer les fichiers.',
            'status.error.repair': 'Erreur repair: {message}',

            'status.warning.tokenForgot': 'Token oublie',
            'status.warning.enterToken': 'Veuillez entrer un token',
            'status.warning.searchServer': 'Recherche du serveur...',
            'status.warning.validating': 'Validation en cours...',
            'status.warning.cancelled': 'Upload annule',
            'status.warning.cancelledResume': 'Upload annule - vous pourrez reprendre plus tard',
            'status.warning.abandoned': 'Transfert abandonne - Vous pouvez le reprendre plus tard',
            'status.warning.adminCancel': 'Transfert annule par un administrateur',
            'status.warning.analyzing': 'Analyse rapide de la carte...',
            'status.warning.identifying': 'Identification carte...',
            'status.warning.newFiles': '{count} nouveaux fichiers a uploader',
            'status.warning.fullCopy': 'Nouvelle copie complete...',
            'status.warning.resumePrevious': 'Reprise du transfert precedent...',
            'status.warning.resuming': 'Reprise du transfert...',
            'status.warning.reconnecting': 'Reconnexion... ({attempt}/{max})',
            'status.warning.verifying': 'Verification des fichiers...',
            'status.warning.restarting': 'Redemarrage du transfert...',
            'status.warning.resumingProgress': 'Reprise en cours...',
            'status.warning.getCorrupted': 'Recuperation des fichiers corrompus...',
            'status.warning.prepareRepair': 'Preparation de {count} fichiers a reparer...',
            'status.warning.initRepair': 'Initialisation du repair...',
            'status.warning.repairing': 'Reparation de {count} fichiers...',
            'status.warning.waitResume': 'Reprise en attente ({percent}%) - Selectionnez le dossier "{folder}"',

            'status.success.filesSelected': '{count} fichiers selectionnes',
            'status.success.resumeAuthorized': 'Reprise autorisee par l\'administrateur',
            'status.success.unblocked': 'Vous avez ete debloque par l\'administrateur',
            'status.success.unblockedResume': 'Vous avez ete debloque ! Vous pouvez reprendre votre transfert.',

            'status.info.ready': 'Pret pour un nouvel upload',

            // --- UI dynamique ---
            'ui.calculating': 'Calcul des signatures rapides...',
            'ui.analyzing': 'Analyse en cours...',
            'ui.transferComplete': 'Transfert termine',
            'ui.verifyProgress': 'Verification en cours...',
            'ui.verifying': 'Verification...',
            'ui.errorProgress': 'ERREUR - {percent}%',
            'ui.filesCount': '{current}/{total}',
            'ui.fileSummary': '{count} fichiers - {size}',
            'ui.moreFiles': '... et {count} autres fichiers',
            'ui.blockedMessage': 'Vous avez ete temporairement bloque. Veuillez contacter un administrateur.',
            'ui.storageWarning': 'Stockage persistant indisponible. Votre progression sera perdue si vous fermez l\'onglet.',
            'ui.connectionError': 'Connexion impossible a {server}',

            // --- Date validation ---
            'date.future': 'Date dans le futur (non autorise)',
            'date.tooOld': 'Plus de {days} jours (non autorise)',

            // --- Aliases courts pour compatibilite code ---
            'error.noFilesSelected': 'Aucun fichier selectionne',
            'error.noValidFilesFiltered': 'Aucun fichier valide trouve (fichiers systeme filtres)',
            'error.noValidFiles': 'Aucun fichier valide trouve',
            'error.uploadInProgress': 'Un upload est deja en cours',
            'error.blocked': '⚠️ Vous avez ete temporairement bloque. Veuillez contacter un administrateur.',
            'error.blockedByAdmin': 'Bloque par un administrateur',
            'error.initFailed': 'Erreur initialisation',
            'error.connectionLost': 'Connexion perdue. Cliquez sur Reprendre quand le reseau est retabli.',
            'error.connectionCheck': 'Connexion perdue - verifiez votre reseau',
            'error.uploadInterrupted': 'Upload interrompu - device bloque',
            'error.timeout': 'Timeout ({seconds}s) - connexion trop lente',
            'error.chunkFailed': 'Echec upload chunk {index}: {error}',
            'error.finalizeFailed': 'Erreur finalisation',
            'error.filesIncomplete': 'Fichiers incomplets: {completed}/{total}',
            'error.serverError': 'Erreur serveur lors de la finalisation',
            'error.serverStatus': 'Erreur serveur: {status}',
            'error.resumeFailed': 'Impossible de reprendre: {error}',
            'error.pausedByAdmin': 'Transfert mis en pause par un administrateur. Veuillez patienter.',
            'error.noUploadInProgress': 'Erreur: pas d\'upload en cours',
            'error.repairImpossible': 'Repair impossible: {message}',
            'error.sourceFilesUnavailable': 'Les fichiers source ne sont plus disponibles. Veuillez re-selectionner la carte.',
            'error.reselectCard': 'Veuillez re-selectionner la carte source pour reparer les fichiers.',
            'error.repair': 'Erreur repair: {error}',
            'error.xxhashNotLoaded': 'Librairie xxhash non chargee. Rechargez la page.',
            'error.xxhashCreate64': 'xxhash initialise mais create64 non disponible',
            'error.enterToken': 'Veuillez entrer un token',
            'error.invalidName': 'Nom invalide',
            'error.reservedNumber': 'Le numero 00 est reserve au staff. "{name}" n\'est pas dans la liste des cadreurs officiels.',
            'error.serverNotFound': 'Serveur non trouve. Verifiez votre connexion.',
            'error.invalidToken': 'Token invalide ou expire',
            'error.connectionFailed': 'Erreur de connexion au serveur',
            'error.futureDateNotAllowed': '⛔ Date dans le futur (non autorise)',
            'error.tooOldDate': '⛔ Plus de {days} jours (non autorise)',
            'error.withPrefix': 'Erreur: {message}',

            'status.filesSelected': '{count} fichiers selectionnes',
            'status.analyzing': 'Analyse rapide de la carte...',
            'status.computingHash': 'Calcul des signatures rapides...',
            'status.identifying': 'Identification carte...',
            'status.analyzeProgress': 'Analyse en cours...',
            'status.cancelled': 'Upload annule',
            'status.uploadStopped': '🚫 Upload arrete - {reason}',
            'status.deltaFiles': '{count} nouveaux fichiers a uploader',
            'status.newCopy': 'Nouvelle copie complete...',
            'status.resuming': 'Reprise du transfert...',
            'status.reconnecting': 'Reconnexion... ({attempt}/{max})',
            'status.reconnectDelay': 'Reconnexion en cours... Prochaine tentative dans {seconds}s',
            'status.transferComplete': 'Transfert termine',
            'status.verifyingProgress': 'Verification en cours...',
            'status.verifyingFiles': 'Verification des fichiers...',
            'status.verifying': 'Verification...',
            'status.verifyingFile': 'Verification: {file} ({size} GB)...',
            'status.restarting': 'Redemarrage du transfert...',
            'status.resumeProgress': 'Reprise en cours...',
            'status.cancelledWithResume': 'Upload annule - vous pourrez reprendre plus tard',
            'status.ready': 'Pret pour un nouvel upload',
            'status.abandoned': 'Transfert abandonne - Vous pouvez le reprendre plus tard',
            'status.adminResume': '✅ Reprise autorisee par l\'administrateur',
            'status.adminCancelled': '⚠️ Transfert annule par un administrateur',
            'status.unblocked': '✅ Vous avez ete debloque par l\'administrateur',
            'status.unblockedResume': '✅ Vous avez ete debloque ! Vous pouvez reprendre votre transfert.',
            'status.fetchingCorrupted': 'Recuperation des fichiers corrompus...',
            'status.noCorruptedFiles': 'Aucun fichier corrompu a reparer',
            'status.preparingRepair': 'Preparation de {count} fichiers a reparer...',
            'status.initRepair': 'Initialisation du repair...',
            'status.repairing': 'Reparation de {count} fichiers...',
            'status.tokenForgotten': 'Token oublie',
            'status.searchingServer': 'Recherche du serveur...',
            'status.resumeWaiting': 'Reprise en attente ({progress}%) - Selectionnez le dossier "{folder}"',

            'confirm.cancel': 'Voulez-vous vraiment annuler le transfert ?',
            'confirm.abandon': 'Voulez-vous vraiment abandonner ce transfert ?\n\nVous pourrez le reprendre plus tard.',
            'confirm.resumeUpload': 'Un upload interrompu a ete detecte:\n\nDossier: {folder}\nFichiers: {completed}/{total} completes\nProgres: {progress}%\n\nVoulez-vous reprendre cet upload?',

            'files.summary': '{count} fichiers • {size}',
            'files.andMore': '... et {count} autres fichiers',

            'notification.complete': 'O-GMIT - Transfert termine ✅',
            'notification.verified': '{count} fichiers verifies sans corruption',

            'alert.blocked': 'UPLOAD ARRETE\n\nVotre appareil a ete bloque par un administrateur.\n\nRaison: {reason}\n\nVous ne pouvez plus uploader de fichiers tant que vous etes bloque.',
            'alert.duplicateExact': 'ATTENTION: Upload potentiellement en double!\n\n{info}\n\nVoulez-vous quand meme uploader ces fichiers?',
            'alert.duplicatePartial': 'ATTENTION: Fichiers potentiellement deja uploades!\n\n{info}:\n{files}\nVoulez-vous quand meme uploader ces fichiers?',

            'duplicate.exact': 'Ces fichiers ont deja ete uploades le {date} ({project}, {cadreur}, {shootDate})',
            'duplicate.partial': '{count} fichier(s) sur {total} semblent avoir deja ete uploades',
            'duplicate.uploadedOn': 'uploade le {date}',
            'duplicate.andMore': '... et {count} autre(s)',

            'warning.attention': 'ATTENTION',
            'warning.storageUnavailable': '⚠️ Stockage persistant indisponible. Votre progression sera perdue si vous fermez l\'onglet.',
            'warning.storageCritical': 'Impossible de sauvegarder votre progression.\nNe fermez/rechargez PAS cette page, vous perdriez tout.',

            'corrupted.default': 'Certains fichiers n\'ont pas ete transferes correctement.'
        },

        // ============================================================
        // ENGLISH
        // ============================================================
        en: {
            // --- Form labels ---
            'form.name': 'Operator name',
            'form.name.placeholder': 'Your name',
            'form.number': 'Race number',
            'form.number.placeholder': 'Ex: 42',
            'form.camera': 'Camera',
            'form.camera.placeholder': 'Camera name',
            'form.camera.loading': '-- Loading... --',
            'form.camera.select': '-- Select --',
            'form.camera.other': '+ Other...',
            'form.date': 'Shoot date',

            // --- Config summary ---
            'summary.name': 'Name',
            'summary.number': 'No.',
            'summary.camera': 'Camera',
            'summary.date': 'Date',

            // --- Import mode buttons ---
            'btn.folder': 'Full card',
            'btn.files': 'Files',

            // --- Action buttons ---
            'btn.back': 'Back',
            'btn.clear': 'Clear list',
            'btn.start': 'Start upload',
            'btn.pause': 'Pause',
            'btn.resume': 'Resume',
            'btn.cancel': 'Cancel',
            'btn.repair': 'Repair',
            'btn.abandon': 'Abandon',
            'btn.newUpload': 'New upload',
            'btn.ok': 'OK',
            'btn.continue': 'Continue anyway',
            'btn.newCopy': 'New copy',
            'btn.copyAll': 'Copy all',
            'btn.newFiles': '{count} new',
            'btn.restart': 'Restart',

            // --- Decision modals ---
            'modal.exactMatch.title': 'Files already imported',
            'modal.exactMatch.message': 'These {count} files have already been transferred.',
            'modal.partialMatch.title': 'Existing files detected',
            'modal.partialMatch.message': '{existing} files already copied, {new} new.',
            'modal.resumable.title': 'Transfer interrupted',
            'modal.resumable.message': 'A previous transfer ({progress}%) can be resumed.',

            // --- Section titles ---
            'section.transfer': 'Transfer in progress',
            'section.complete': 'Transfer complete',
            'section.error': 'Verification error',
            'section.folderSelect': 'Card selection',
            'section.filesSelect': 'File selection',

            // --- Progress stats ---
            'stats.files': 'Files',
            'stats.speed': 'Speed',
            'stats.eta': 'Time left',
            'stats.currentFile': 'Current file:',

            // --- Drop zone ---
            'drop.folder': 'Drop your folder here',
            'drop.files': 'Drop your files here',
            'drop.hintFolder': 'or click to select a folder',
            'drop.hintFiles': 'or click to select files',

            // --- Wake Lock ---
            'wakelock.enabled': 'Sleep blocked',
            'wakelock.disabled': 'Sleep allowed',
            'wakelock.hint': 'Uses more battery',

            // --- Complete messages ---
            'complete.verified': 'All files have been verified and certified without corruption',
            'complete.summary': '{count} files transferred ({size})',

            // --- v13.6.0: Guest email collection ---
            'email.prompt': 'Receive the footage after the event?',
            'email.register': 'Enter my email',
            'email.placeholder': 'your@email.com',
            'email.submit': 'Send',
            'email.success': 'Email registered! You will receive a download link.',
            'email.error.empty': 'Please enter your email',
            'email.error.invalid': 'Invalid email format',
            'email.error.server': 'Server error, try again later',
            'email.error.network': 'Network error, check your connection',
            'email.error.missing': 'Missing parameters',

            // --- Corrupted messages ---
            'corrupted.message': 'Some files were not transferred correctly.',
            'corrupted.repairInfo': 'The source card must be inserted to repair the files.',

            // --- Firefox modal ---
            'firefox.title': 'Browser not recommended',
            'firefox.message': 'Firefox on Android may crash when selecting large folders.',
            'firefox.recommend': 'We recommend Chrome or Safari for a better experience.',

            // --- Decision modals ---
            'modal.title': 'Choice required',
            'modal.existing': 'already copied',
            'modal.new': 'new',
            'modal.attention': 'Warning',

            // --- Loading ---
            'loading.config': 'Loading configuration...',
            'loading.default': 'Loading...',

            // --- Status messages (showStatus) ---
            'status.error.reload': 'Error: {message}. Reload the page.',
            'status.error.guestDisabled': 'Guest mode not enabled. Contact the administrator.',
            'status.error.guestToken': 'Error: guest token not configured',
            'status.error.enterName': 'Please enter your name',
            'status.error.enterNumber': 'Please enter your race number',
            'status.error.invalidName': 'Invalid name or number',
            'status.error.selectCamera': 'Please select a camera',
            'status.error.selectDate': 'Please select a shoot date',
            'status.error.noFile': 'No valid file found',
            'status.error.noFileSelected': 'No file selected',
            'status.error.noFileValid': 'No valid file found (system files filtered)',
            'status.error.uploadInProgress': 'An upload is already in progress',
            'status.error.noUpload': 'Error: no upload in progress',
            'status.error.connection': 'Server connection error',
            'status.error.tokenInvalid': 'Invalid or expired token',
            'status.error.serverError': 'Server error: {status}',
            'status.error.serverNotFound': 'Server not found. Check your connection.',
            'status.error.generic': 'Error: {message}',
            'status.error.resumeImpossible': 'Cannot resume transfer: {message}',
            'status.error.resumeReason': 'Cannot resume: {reason}',
            'status.error.repairImpossible': 'Repair impossible: {message}',
            'status.error.noCorrupted': 'No corrupted files to repair',
            'status.error.sourceUnavailable': 'Source files are no longer available. Please re-select the card.',
            'status.error.reselectCard': 'Please re-select the source card to repair files.',
            'status.error.repair': 'Repair error: {message}',

            'status.warning.tokenForgot': 'Token forgotten',
            'status.warning.enterToken': 'Please enter a token',
            'status.warning.searchServer': 'Searching for server...',
            'status.warning.validating': 'Validating...',
            'status.warning.cancelled': 'Upload cancelled',
            'status.warning.cancelledResume': 'Upload cancelled - you can resume later',
            'status.warning.abandoned': 'Transfer abandoned - You can resume later',
            'status.warning.adminCancel': 'Transfer cancelled by administrator',
            'status.warning.analyzing': 'Quick card analysis...',
            'status.warning.identifying': 'Identifying card...',
            'status.warning.newFiles': '{count} new files to upload',
            'status.warning.fullCopy': 'New full copy...',
            'status.warning.resumePrevious': 'Resuming previous transfer...',
            'status.warning.resuming': 'Resuming transfer...',
            'status.warning.reconnecting': 'Reconnecting... ({attempt}/{max})',
            'status.warning.verifying': 'Verifying files...',
            'status.warning.restarting': 'Restarting transfer...',
            'status.warning.resumingProgress': 'Resuming...',
            'status.warning.getCorrupted': 'Getting corrupted files...',
            'status.warning.prepareRepair': 'Preparing {count} files to repair...',
            'status.warning.initRepair': 'Initializing repair...',
            'status.warning.repairing': 'Repairing {count} files...',
            'status.warning.waitResume': 'Resume pending ({percent}%) - Select folder "{folder}"',

            'status.success.filesSelected': '{count} files selected',
            'status.success.resumeAuthorized': 'Resume authorized by administrator',
            'status.success.unblocked': 'You have been unblocked by the administrator',
            'status.success.unblockedResume': 'You have been unblocked! You can resume your transfer.',

            'status.info.ready': 'Ready for a new upload',

            // --- Dynamic UI ---
            'ui.calculating': 'Calculating quick signatures...',
            'ui.analyzing': 'Analyzing...',
            'ui.transferComplete': 'Transfer complete',
            'ui.verifyProgress': 'Verification in progress...',
            'ui.verifying': 'Verifying...',
            'ui.errorProgress': 'ERROR - {percent}%',
            'ui.filesCount': '{current}/{total}',
            'ui.fileSummary': '{count} files - {size}',
            'ui.moreFiles': '... and {count} more files',
            'ui.blockedMessage': 'You have been temporarily blocked. Please contact an administrator.',
            'ui.storageWarning': 'Persistent storage unavailable. Your progress will be lost if you close the tab.',
            'ui.connectionError': 'Cannot connect to {server}',

            // --- Date validation ---
            'date.future': 'Date in the future (not allowed)',
            'date.tooOld': 'More than {days} days ago (not allowed)',

            // --- Short aliases for code compatibility ---
            'error.noFilesSelected': 'No file selected',
            'error.noValidFilesFiltered': 'No valid file found (system files filtered)',
            'error.noValidFiles': 'No valid file found',
            'error.uploadInProgress': 'An upload is already in progress',
            'error.blocked': '⚠️ You have been temporarily blocked. Please contact an administrator.',
            'error.blockedByAdmin': 'Blocked by an administrator',
            'error.initFailed': 'Initialization error',
            'error.connectionLost': 'Connection lost. Click Resume when network is restored.',
            'error.connectionCheck': 'Connection lost - check your network',
            'error.uploadInterrupted': 'Upload interrupted - device blocked',
            'error.timeout': 'Timeout ({seconds}s) - connection too slow',
            'error.chunkFailed': 'Chunk {index} upload failed: {error}',
            'error.finalizeFailed': 'Finalization error',
            'error.filesIncomplete': 'Incomplete files: {completed}/{total}',
            'error.serverError': 'Server error during finalization',
            'error.serverStatus': 'Server error: {status}',
            'error.resumeFailed': 'Cannot resume: {error}',
            'error.pausedByAdmin': 'Transfer paused by an administrator. Please wait.',
            'error.noUploadInProgress': 'Error: no upload in progress',
            'error.repairImpossible': 'Repair impossible: {message}',
            'error.sourceFilesUnavailable': 'Source files are no longer available. Please re-select the card.',
            'error.reselectCard': 'Please re-select the source card to repair files.',
            'error.repair': 'Repair error: {error}',
            'error.xxhashNotLoaded': 'xxhash library not loaded. Reload the page.',
            'error.xxhashCreate64': 'xxhash initialized but create64 not available',
            'error.enterToken': 'Please enter a token',
            'error.invalidName': 'Invalid name',
            'error.reservedNumber': 'Number 00 is reserved for staff. "{name}" is not in the official operators list.',
            'error.serverNotFound': 'Server not found. Check your connection.',
            'error.invalidToken': 'Invalid or expired token',
            'error.connectionFailed': 'Server connection error',
            'error.futureDateNotAllowed': '⛔ Date in the future (not allowed)',
            'error.tooOldDate': '⛔ More than {days} days ago (not allowed)',
            'error.withPrefix': 'Error: {message}',

            'status.filesSelected': '{count} files selected',
            'status.analyzing': 'Quick card analysis...',
            'status.computingHash': 'Calculating quick signatures...',
            'status.identifying': 'Identifying card...',
            'status.analyzeProgress': 'Analyzing...',
            'status.cancelled': 'Upload cancelled',
            'status.uploadStopped': '🚫 Upload stopped - {reason}',
            'status.deltaFiles': '{count} new files to upload',
            'status.newCopy': 'New full copy...',
            'status.resuming': 'Resuming transfer...',
            'status.reconnecting': 'Reconnecting... ({attempt}/{max})',
            'status.reconnectDelay': 'Reconnecting... Next attempt in {seconds}s',
            'status.transferComplete': 'Transfer complete',
            'status.verifyingProgress': 'Verification in progress...',
            'status.verifyingFiles': 'Verifying files...',
            'status.verifying': 'Verifying...',
            'status.verifyingFile': 'Verifying: {file} ({size} GB)...',
            'status.restarting': 'Restarting transfer...',
            'status.resumeProgress': 'Resuming...',
            'status.cancelledWithResume': 'Upload cancelled - you can resume later',
            'status.ready': 'Ready for a new upload',
            'status.abandoned': 'Transfer abandoned - You can resume later',
            'status.adminResume': '✅ Resume authorized by administrator',
            'status.adminCancelled': '⚠️ Transfer cancelled by administrator',
            'status.unblocked': '✅ You have been unblocked by the administrator',
            'status.unblockedResume': '✅ You have been unblocked! You can resume your transfer.',
            'status.fetchingCorrupted': 'Getting corrupted files...',
            'status.noCorruptedFiles': 'No corrupted files to repair',
            'status.preparingRepair': 'Preparing {count} files to repair...',
            'status.initRepair': 'Initializing repair...',
            'status.repairing': 'Repairing {count} files...',
            'status.tokenForgotten': 'Token forgotten',
            'status.searchingServer': 'Searching for server...',
            'status.resumeWaiting': 'Resume pending ({progress}%) - Select folder "{folder}"',

            'confirm.cancel': 'Are you sure you want to cancel the transfer?',
            'confirm.abandon': 'Are you sure you want to abandon this transfer?\n\nYou can resume later.',
            'confirm.resumeUpload': 'An interrupted upload was detected:\n\nFolder: {folder}\nFiles: {completed}/{total} completed\nProgress: {progress}%\n\nDo you want to resume this upload?',

            'files.summary': '{count} files • {size}',
            'files.andMore': '... and {count} more files',

            'notification.complete': 'O-GMIT - Transfer complete ✅',
            'notification.verified': '{count} files verified without corruption',

            'alert.blocked': 'UPLOAD STOPPED\n\nYour device has been blocked by an administrator.\n\nReason: {reason}\n\nYou cannot upload files while blocked.',
            'alert.duplicateExact': 'WARNING: Potentially duplicate upload!\n\n{info}\n\nDo you still want to upload these files?',
            'alert.duplicatePartial': 'WARNING: Potentially already uploaded files!\n\n{info}:\n{files}\nDo you still want to upload these files?',

            'duplicate.exact': 'These files were already uploaded on {date} ({project}, {cadreur}, {shootDate})',
            'duplicate.partial': '{count} file(s) out of {total} appear to have already been uploaded',
            'duplicate.uploadedOn': 'uploaded on {date}',
            'duplicate.andMore': '... and {count} more',

            'warning.attention': 'WARNING',
            'warning.storageUnavailable': '⚠️ Persistent storage unavailable. Your progress will be lost if you close the tab.',
            'warning.storageCritical': 'Unable to save your progress.\nDo NOT close/reload this page, you would lose everything.',

            'corrupted.default': 'Some files were not transferred correctly.'
        }
    },

    /**
     * Initialise i18n avec detection automatique de la langue navigateur
     */
    init() {
        // Verifier localStorage pour preference utilisateur
        const savedLang = localStorage.getItem('ogmit_lang');
        if (savedLang && this.translations[savedLang]) {
            this.currentLang = savedLang;
        } else {
            // Detection langue navigateur
            const browserLang = (navigator.language || navigator.userLanguage || 'fr').slice(0, 2).toLowerCase();
            this.currentLang = this.translations[browserLang] ? browserLang : 'fr';
        }
        console.log(`[i18n] Langue: ${this.currentLang}`);

        // v13.5.1: Mettre a jour le DOM et attacher le click handler
        const setupSelector = () => {
            this.updateDOM();
            this.updateLangSelector();
            // Attacher le click handler (plus fiable que onclick inline)
            const selector = document.getElementById('langSelector');
            if (selector) {
                selector.addEventListener('click', (e) => {
                    e.preventDefault();
                    console.log('[i18n] Click detecte, langue actuelle:', this.currentLang);
                    this.toggleLang();
                });
                console.log('[i18n] Event listener attache au selecteur');
            }
        };

        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', setupSelector);
        } else {
            setupSelector();
        }
    },

    /**
     * Recupere une traduction avec support des parametres
     * @param {string} key - Cle de traduction (ex: 'btn.start')
     * @param {Object} params - Parametres a remplacer (ex: {count: 5})
     * @returns {string} Texte traduit
     */
    t(key, params = {}) {
        let text = this.translations[this.currentLang]?.[key]
                || this.translations['fr']?.[key]
                || key;

        // Remplacer {param} par la valeur
        if (params && typeof params === 'object') {
            text = text.replace(/\{(\w+)\}/g, (match, k) => {
                return params[k] !== undefined ? params[k] : match;
            });
        }

        return text;
    },

    /**
     * Change la langue et met a jour le DOM
     * @param {string} lang - Code langue ('fr' ou 'en')
     */
    setLang(lang) {
        if (this.translations[lang]) {
            this.currentLang = lang;
            localStorage.setItem('ogmit_lang', lang);
            this.updateDOM();
            this.updateLangSelector();
            console.log(`[i18n] Langue changee: ${lang}`);
        }
    },

    /**
     * Bascule entre FR et EN
     */
    toggleLang() {
        const newLang = this.currentLang === 'fr' ? 'en' : 'fr';
        this.setLang(newLang);
    },

    /**
     * Met a jour tous les elements avec data-i18n
     */
    updateDOM() {
        // Elements avec data-i18n (textContent)
        document.querySelectorAll('[data-i18n]').forEach(el => {
            const key = el.dataset.i18n;
            if (key) {
                el.textContent = this.t(key);
            }
        });

        // Placeholders avec data-i18n-placeholder
        document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
            const key = el.dataset.i18nPlaceholder;
            if (key) {
                el.placeholder = this.t(key);
            }
        });

        // Attribut lang du document
        document.documentElement.lang = this.currentLang;
    },

    /**
     * Met a jour le selecteur de langue avec drapeaux
     * v13.5.0: Affiche drapeau + code langue
     */
    updateLangSelector() {
        const selector = document.getElementById('langSelector');
        if (selector) {
            const flags = { fr: '🇫🇷', en: '🇬🇧' };
            const flag = flags[this.currentLang] || '🌐';
            selector.innerHTML = `${flag} ${this.currentLang.toUpperCase()}`;
            selector.title = this.currentLang === 'fr' ? 'Switch to English 🇬🇧' : 'Passer en Français 🇫🇷';
        }
    },

    /**
     * Retourne la langue courante
     */
    getLang() {
        return this.currentLang;
    }
};

// Initialiser au chargement du module
I18N.init();

// Exports globaux
window.I18N = I18N;
window.t = (key, params) => I18N.t(key, params);
