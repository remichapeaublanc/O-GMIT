#!/bin/bash
# O-GMIT Notes - Build Script
# ============================

set -e

echo "🔨 Building O-GMIT Notes Capacitor App..."

# Navigate to app directory
cd "$(dirname "$0")/.."

# Install dependencies
echo "📦 Installing dependencies..."
npm install

# Build for iOS
build_ios() {
    echo "🍎 Building for iOS..."
    npx cap add ios 2>/dev/null || true
    npx cap sync ios
    echo "✅ iOS build ready. Open in Xcode:"
    echo "   npx cap open ios"
}

# Build for Android
build_android() {
    echo "🤖 Building for Android..."
    npx cap add android 2>/dev/null || true
    npx cap sync android
    echo "✅ Android build ready. Open in Android Studio:"
    echo "   npx cap open android"
}

# Parse arguments
case "$1" in
    ios)
        build_ios
        ;;
    android)
        build_android
        ;;
    all)
        build_ios
        build_android
        ;;
    *)
        echo "Usage: $0 {ios|android|all}"
        echo ""
        echo "Commands:"
        echo "  ios      - Build and sync iOS project"
        echo "  android  - Build and sync Android project"
        echo "  all      - Build both platforms"
        exit 1
        ;;
esac

echo ""
echo "🎉 Build complete!"
