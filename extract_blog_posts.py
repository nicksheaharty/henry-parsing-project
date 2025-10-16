#!/usr/bin/env python3
"""
Script to extract blog post data from WordPress XML export file.
Extracts title, images (URLs), and story text from each blog post.
"""

import xml.etree.ElementTree as ET
import csv
import re
from html import unescape
from urllib.parse import urlparse
import os
from xml.etree.ElementTree import ParseError

def clean_text(text):
    """Clean HTML content and extract readable text."""
    if not text:
        return ""
    
    # Remove HTML tags but preserve line breaks and paragraph structure
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</p>', '\n\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<p[^>]*>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'</h[1-6]>', '\n\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<h[1-6][^>]*>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<div[^>]*>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'</div>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)  # Remove remaining HTML tags
    
    # Decode HTML entities
    text = unescape(text)
    
    # Clean up whitespace but preserve line breaks
    text = re.sub(r'[ \t]+', ' ', text)  # Normalize spaces and tabs only
    text = re.sub(r'\n\s*\n\s*\n', '\n\n', text)  # Normalize multiple line breaks
    text = text.strip()
    
    # Remove common navigation/sidebar patterns
    text = remove_navigation_content(text)
    
    return text

def remove_navigation_content(text):
    """Remove navigation, sidebar, and other non-article content."""
    # Common patterns that indicate navigation/sidebar content
    patterns_to_remove = [
        # Popular/Featured content sections
        r'Popular Reviews Featured.*?(?=More in|$)',
        r'Featured.*?(?=More in|$)',
        r'More in .*?Reviews.*?(?=More in|$)',
        r'More in .*?Featured.*?(?=More in|$)',
        # Author name repetitions (common in sidebars)
        r'(\w+\s+\w+)\s+\1\s+\1',  # Remove triple author name repetitions
        r'(\w+\s+\w+)\s+\1',  # Remove double author name repetitions
        # Navigation links patterns
        r'The Moviegoer.*?The Moviegoer.*?The Moviegoer',
        # Category/tag patterns
        r'More in .*?(?=\s+\w+\s+\w+|\s*$)',
        # Clean up excessive whitespace after removals
        r'\s{3,}',  # Replace 3+ spaces with single space
    ]
    
    for pattern in patterns_to_remove:
        text = re.sub(pattern, '', text, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove lines that are just author names repeated
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        line = line.strip()
        # Skip empty lines
        if not line:
            continue
        
        # Skip lines that are just repeated author names
        words = line.split()
        if len(words) >= 2:
            # Check if it's a pattern like "FirstName LastName FirstName LastName FirstName LastName"
            if len(words) >= 4 and len(set(words)) <= 2:
                continue
        
        # Skip lines that are just "More in [Category]" patterns
        if re.match(r'^More in\s+.*?$', line, re.IGNORECASE):
            continue
            
        cleaned_lines.append(line)
    
    # Join back and clean up
    result = '\n'.join(cleaned_lines)
    
    # Final cleanup - remove excessive whitespace
    result = re.sub(r'\n\s*\n\s*\n+', '\n\n', result)  # Max 2 consecutive newlines
    result = re.sub(r'\s+', ' ', result)  # Single spaces
    
    return result.strip()

def extract_images_from_content(content):
    """Extract image URLs from HTML content."""
    if not content:
        return []
    
    # Find all img tags with src attributes
    img_pattern = r'<img[^>]+src=["\']([^"\']+)["\'][^>]*>'
    images = re.findall(img_pattern, content, re.IGNORECASE)
    
    # Also look for background images in style attributes
    bg_pattern = r'background-image:\s*url\(["\']?([^"\')\s]+)["\']?\)'
    bg_images = re.findall(bg_pattern, content, re.IGNORECASE)
    
    # Combine and deduplicate
    all_images = list(set(images + bg_images))
    
    # Filter out data URLs and invalid URLs
    valid_images = []
    for img_url in all_images:
        if img_url.startswith('http') and not img_url.startswith('data:'):
            valid_images.append(img_url)
    
    return valid_images

def extract_thumbnail_url(post_meta):
    """Extract thumbnail URL from post meta data."""
    if not post_meta:
        return ""
    
    # Look for thumbnail_id in postmeta
    for meta in post_meta:
        if meta.find('wp:meta_key') is not None and meta.find('wp:meta_value') is not None:
            key = meta.find('wp:meta_key').text
            value = meta.find('wp:meta_value').text
            if key == '_thumbnail_id':
                # Find the attachment with this ID
                return value
    
    return ""

def parse_xml_line_by_line(xml_file_path):
    """Fallback method to parse XML line by line when standard parsing fails."""
    print("Using line-by-line parsing method...")
    
    blog_posts = []
    
    with open(xml_file_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()
    
    print(f"Processing {len(lines)} lines...")
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        
        # Look for item start
        if '<item>' in line:
            post_data = extract_post_from_lines(lines, i)
            if post_data:
                blog_posts.append(post_data)
                print(f"Extracted: {post_data['title']}")
            
            # Skip to next item
            while i < len(lines) and '</item>' not in lines[i]:
                i += 1
        
        i += 1
    
    return blog_posts

def extract_post_from_lines(lines, start_idx):
    """Extract a single post from lines starting at start_idx."""
    post_data = {
        'title': '',
        'link': '',
        'publication_date': '',
        'author': '',
        'story_text': '',
        'images': '',
        'image_count': 0,
        'thumbnail_id': ''
    }
    
    i = start_idx
    in_content = False
    content_lines = []
    
    while i < len(lines) and '</item>' not in lines[i]:
        line = lines[i].strip()
        
        # Extract title
        if line.startswith('<title>') and line.endswith('</title>') and 'wp:attachment_url' not in line:
            post_data['title'] = line[7:-8].strip()
        
        # Extract link
        elif line.startswith('<link>') and line.endswith('</link>') and 'wp:attachment_url' not in line:
            post_data['link'] = line[6:-7].strip()
        
        # Extract pubDate
        elif line.startswith('<pubDate>'):
            post_data['publication_date'] = line[9:-10].strip()
        
        # Extract author
        elif line.startswith('<dc:creator>'):
            post_data['author'] = line[12:-13].strip()
        
        # Check post type
        elif line.startswith('<wp:post_type>'):
            post_type = line[14:-15].strip()
            if post_type != 'post':
                return None  # Not a blog post
        
        # Handle content
        elif '<content:encoded>' in line:
            in_content = True
            if '<![CDATA[' in line:
                content_start = line.find('<![CDATA[') + 9
                content_lines.append(line[content_start:])
        
        elif in_content:
            if '</content:encoded>' in line:
                if ']]>' in line:
                    content_end = line.find(']]>')
                    content_lines.append(line[:content_end])
                in_content = False
            else:
                content_lines.append(line)
        
        i += 1
    
    # Process content
    if content_lines:
        content = '\n'.join(content_lines)
        post_data['story_text'] = clean_text(content)
        images = extract_images_from_content(content)
        post_data['images'] = images[0] if images else ""
        post_data['image_count'] = len(images)
    
    return post_data if post_data['title'] else None

def parse_wordpress_xml(xml_file_path):
    """Parse WordPress XML export and extract blog posts."""
    print(f"Parsing XML file: {xml_file_path}")
    
    # Try to parse the XML file with error handling
    try:
        tree = ET.parse(xml_file_path)
        root = tree.getroot()
    except ParseError as e:
        print(f"XML parsing error: {e}")
        print("Attempting to fix common XML issues...")
        
        # Read the file and try to fix common issues
        with open(xml_file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        # Fix common XML issues
        # Remove null bytes
        content = content.replace('\x00', '')
        
        # Fix unescaped ampersands in URLs
        content = re.sub(r'&(?![a-zA-Z0-9#]+;)', '&amp;', content)
        
        # Try parsing again
        try:
            root = ET.fromstring(content)
        except ParseError as e2:
            print(f"Still unable to parse XML: {e2}")
            print("Falling back to line-by-line parsing...")
            return parse_xml_line_by_line(xml_file_path)
    
    # Define namespaces
    namespaces = {
        'content': 'http://purl.org/rss/1.0/modules/content/',
        'wp': 'http://wordpress.org/export/1.2/',
        'dc': 'http://purl.org/dc/elements/1.1/'
    }
    
    blog_posts = []
    
    # Find all items
    items = root.findall('.//item')
    print(f"Found {len(items)} total items in XML")
    
    for item in items:
        # Check if this is a blog post (not a page or attachment)
        post_type_elem = item.find('wp:post_type', namespaces)
        if post_type_elem is None or post_type_elem.text != 'post':
            continue
        
        # Extract basic post information
        title_elem = item.find('title')
        title = title_elem.text if title_elem is not None else "No Title"
        
        link_elem = item.find('link')
        link = link_elem.text if link_elem is not None else ""
        
        pub_date_elem = item.find('pubDate')
        pub_date = pub_date_elem.text if pub_date_elem is not None else ""
        
        # Extract content
        content_elem = item.find('content:encoded', namespaces)
        content = content_elem.text if content_elem is not None else ""
        
        # Extract author
        creator_elem = item.find('dc:creator', namespaces)
        author = creator_elem.text if creator_elem is not None else ""
        
        # Extract post meta for thumbnail
        post_meta = item.findall('wp:postmeta', namespaces)
        thumbnail_id = extract_thumbnail_url(post_meta)
        
        # Clean the content and extract images
        clean_content = clean_text(content)
        images = extract_images_from_content(content)
        
        # Create post data
        post_data = {
            'title': title,
            'link': link,
            'publication_date': pub_date,
            'author': author,
            'story_text': clean_content,
            'images': images[0] if images else "",
            'image_count': len(images),
            'thumbnail_id': thumbnail_id
        }
        
        blog_posts.append(post_data)
        print(f"Extracted: {title}")
    
    print(f"Found {len(blog_posts)} blog posts")
    return blog_posts

def save_to_csv(blog_posts, output_file):
    """Save blog posts data to CSV file."""
    if not blog_posts:
        print("No blog posts to save")
        return
    
    fieldnames = ['title', 'link', 'publication_date', 'author', 'story_text', 'images', 'image_count', 'thumbnail_id']
    
    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        
        for post in blog_posts:
            writer.writerow(post)
    
    print(f"Saved {len(blog_posts)} blog posts to {output_file}")

def save_to_json(blog_posts, output_file):
    """Save blog posts data to JSON file."""
    import json
    
    if not blog_posts:
        print("No blog posts to save")
        return
    
    with open(output_file, 'w', encoding='utf-8') as jsonfile:
        json.dump(blog_posts, jsonfile, indent=2, ensure_ascii=False)
    
    print(f"Saved {len(blog_posts)} blog posts to {output_file}")

def save_to_tsv(blog_posts, output_file):
    """Save blog posts data to TSV (Tab-Separated Values) file."""
    if not blog_posts:
        print("No blog posts to save")
        return
    
    fieldnames = ['title', 'link', 'publication_date', 'author', 'story_text', 'images', 'image_count', 'thumbnail_id']
    
    with open(output_file, 'w', newline='', encoding='utf-8') as tsvfile:
        writer = csv.DictWriter(tsvfile, fieldnames=fieldnames, delimiter='\t', quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        
        for post in blog_posts:
            writer.writerow(post)
    
    print(f"Saved {len(blog_posts)} blog posts to {output_file}")

def main():
    # File paths
    xml_file = "/Users/nickharty/Downloads/henry parsing project/Squarespace-Wordpress-Export-10-16-2025.xml"
    csv_file = "/Users/nickharty/Downloads/henry parsing project/blog_posts_extracted.csv"
    json_file = "/Users/nickharty/Downloads/henry parsing project/blog_posts_extracted.json"
    tsv_file = "/Users/nickharty/Downloads/henry parsing project/blog_posts_extracted.tsv"
    
    # Check if XML file exists
    if not os.path.exists(xml_file):
        print(f"Error: XML file not found at {xml_file}")
        return
    
    try:
        # Parse the XML and extract blog posts
        blog_posts = parse_wordpress_xml(xml_file)
        
        if blog_posts:
            # Save to multiple formats
            save_to_csv(blog_posts, csv_file)
            save_to_json(blog_posts, json_file)
            save_to_tsv(blog_posts, tsv_file)
            
            # Print summary
            print("\n" + "="*50)
            print("EXTRACTION SUMMARY")
            print("="*50)
            print(f"Total blog posts extracted: {len(blog_posts)}")
            print(f"Output files:")
            print(f"  - CSV: {csv_file}")
            print(f"  - JSON: {json_file}")
            print(f"  - TSV: {tsv_file}")
            
            # Show sample of extracted data
            if blog_posts:
                print(f"\nSample post:")
                sample = blog_posts[0]
                print(f"Title: {sample['title']}")
                print(f"Author: {sample['author']}")
                print(f"Publication Date: {sample['publication_date']}")
                print(f"Story Text (first 200 chars): {sample['story_text'][:200]}...")
                print(f"Images found: {sample['image_count']}")
                if sample['images']:
                    print(f"First image: {sample['images']}")
        else:
            print("No blog posts found in the XML file")
            
    except Exception as e:
        print(f"Error processing XML file: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
