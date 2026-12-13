import { slugify } from "./slug.js";

const [command, ...words] = process.argv.slice(2);
if (command === "slug") {
  console.log(slugify(words.join(" ")));
}
