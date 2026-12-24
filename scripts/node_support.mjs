// The eval fixtures use import.meta.main. Older Node versions leave it undefined.
process.exitCode = import.meta.main ? 0 : 1;
