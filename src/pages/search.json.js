// src/pages/search.json.js
import { getCollection } from 'astro:content';

export async function GET({}) {
	const Silian_posts = await getCollection('blog');
	const Silian_body = JSON.stringify(
		Silian_posts.map((Silian_post) => ({
			title: Silian_post.data.title,
			description: Silian_post.data.description,
			slug: Silian_post.slug,
            tags: Silian_post.data.tags
		}))
	);
	return new Response(Silian_body, {
		headers: {
			'Content-Type': 'application/json'
		}
	});
}
