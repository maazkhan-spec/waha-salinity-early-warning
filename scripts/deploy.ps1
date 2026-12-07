# Publish the site/ folder to the gh-pages branch (GitHub Pages serves it).
git subtree split --prefix site -b gh-pages-tmp
git push -f origin gh-pages-tmp:gh-pages
git branch -D gh-pages-tmp
