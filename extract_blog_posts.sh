#!/bin/bash

# Script to extract blog post data from WordPress XML export file
# This script uses basic shell tools to parse the XML

XML_FILE="/Users/nickharty/Downloads/henry parsing project/Squarespace-Wordpress-Export-10-16-2025.xml"
CSV_FILE="/Users/nickharty/Downloads/henry parsing project/blog_posts_extracted.csv"

echo "Starting blog post extraction from: $XML_FILE"

# Create CSV header
echo "title,link,publication_date,author,story_text,images,image_count,thumbnail_id" > "$CSV_FILE"

# Function to clean HTML content
clean_html() {
    local content="$1"
    # Remove HTML tags but preserve line breaks
    content=$(echo "$content" | sed 's/<br[^>]*>/\n/g')
    content=$(echo "$content" | sed 's/<[^>]*>//g')
    # Replace HTML entities
    content=$(echo "$content" | sed 's/&amp;/\&/g' | sed 's/&lt;/\</g' | sed 's/&gt;/\>/g' | sed 's/&quot;/"/g' | sed 's/&#39;/'"'"'/g')
    # Clean up whitespace
    content=$(echo "$content" | sed 's/[[:space:]]\+/ /g' | sed 's/^[[:space:]]*//' | sed 's/[[:space:]]*$//')
    echo "$content"
}

# Function to extract images from content
extract_images() {
    local content="$1"
    # Extract img src attributes
    local images=$(echo "$content" | grep -o 'src="[^"]*"' | sed 's/src="//g' | sed 's/"//g')
    # Extract background images
    local bg_images=$(echo "$content" | grep -o 'background-image:[[:space:]]*url([^)]*)' | sed 's/background-image:[[:space:]]*url(//g' | sed 's/)//g' | sed 's/["'"'"']//g')
    
    # Combine and filter valid URLs
    local all_images="$images $bg_images"
    local valid_images=""
    local count=0
    
    for img in $all_images; do
        if [[ $img == http* ]]; then
            if [ -z "$valid_images" ]; then
                valid_images="$img"
            else
                valid_images="$valid_images; $img"
            fi
            ((count++))
        fi
    done
    
    echo "$valid_images|$count"
}

# Initialize variables
in_item=false
in_content=false
title=""
link=""
pub_date=""
author=""
content=""
post_type=""
current_content=""

# Process the XML file line by line
while IFS= read -r line; do
    # Check for start of item
    if [[ $line == *"<item>"* ]]; then
        in_item=true
        title=""
        link=""
        pub_date=""
        author=""
        content=""
        post_type=""
        current_content=""
        continue
    fi
    
    # Check for end of item
    if [[ $line == *"</item>"* ]] && [[ $in_item == true ]]; then
        # Only process if this is a blog post
        if [[ $post_type == "post" ]] && [[ -n "$title" ]]; then
            # Clean the content
            clean_content=$(clean_html "$current_content")
            
            # Extract images
            image_data=$(extract_images "$current_content")
            images=$(echo "$image_data" | cut -d'|' -f1)
            image_count=$(echo "$image_data" | cut -d'|' -f2)
            
            # Escape CSV fields (handle commas and quotes)
            title_escaped=$(echo "$title" | sed 's/"/""/g')
            link_escaped=$(echo "$link" | sed 's/"/""/g')
            pub_date_escaped=$(echo "$pub_date" | sed 's/"/""/g')
            author_escaped=$(echo "$author" | sed 's/"/""/g')
            content_escaped=$(echo "$clean_content" | sed 's/"/""/g')
            images_escaped=$(echo "$images" | sed 's/"/""/g')
            
            # Write to CSV
            echo "\"$title_escaped\",\"$link_escaped\",\"$pub_date_escaped\",\"$author_escaped\",\"$content_escaped\",\"$images_escaped\",\"$image_count\",\"\"" >> "$CSV_FILE"
            
            echo "Extracted: $title"
        fi
        
        in_item=false
        in_content=false
        continue
    fi
    
    # Extract data from within item
    if [[ $in_item == true ]]; then
        # Extract title
        if [[ $line == *"<title>"* ]] && [[ $line == *"</title>"* ]]; then
            title=$(echo "$line" | sed 's/.*<title>//' | sed 's/<\/title>.*//')
        fi
        
        # Extract link
        if [[ $line == *"<link>"* ]] && [[ $line != *"<wp:attachment_url>"* ]]; then
            link=$(echo "$line" | sed 's/.*<link>//' | sed 's/<\/link>.*//')
        fi
        
        # Extract publication date
        if [[ $line == *"<pubDate>"* ]]; then
            pub_date=$(echo "$line" | sed 's/.*<pubDate>//' | sed 's/<\/pubDate>.*//')
        fi
        
        # Extract author
        if [[ $line == *"<dc:creator>"* ]]; then
            author=$(echo "$line" | sed 's/.*<dc:creator>//' | sed 's/<\/dc:creator>.*//')
        fi
        
        # Check for post type
        if [[ $line == *"<wp:post_type>"* ]]; then
            post_type=$(echo "$line" | sed 's/.*<wp:post_type>//' | sed 's/<\/wp:post_type>.*//')
        fi
        
        # Check for content start
        if [[ $line == *"<content:encoded>"* ]]; then
            in_content=true
            # Extract content from CDATA
            if [[ $line == *"<![CDATA["* ]]; then
                current_content=$(echo "$line" | sed 's/.*<!\[CDATA\[//' | sed 's/\]\]>.*//')
            else
                current_content=""
            fi
            continue
        fi
        
        # Collect content lines
        if [[ $in_content == true ]]; then
            if [[ $line == *"</content:encoded>"* ]]; then
                # End of content
                if [[ $line == *"]]>"* ]]; then
                    current_content="$current_content$(echo "$line" | sed 's/\]\]><\/content:encoded>.*//')"
                fi
                in_content=false
            else
                current_content="$current_content$line"
            fi
        fi
    fi
done < "$XML_FILE"

echo ""
echo "Extraction completed!"
echo "Output file: $CSV_FILE"
echo ""
echo "Checking results..."

# Count lines in CSV (subtract 1 for header)
if [ -f "$CSV_FILE" ]; then
    total_lines=$(wc -l < "$CSV_FILE")
    blog_posts=$((total_lines - 1))
    echo "Total blog posts extracted: $blog_posts"
    
    if [ $blog_posts -gt 0 ]; then
        echo ""
        echo "Sample of first post:"
        echo "===================="
        # Show first data line (skip header)
        tail -n +2 "$CSV_FILE" | head -n 1 | cut -d',' -f1-3
    fi
else
    echo "Error: CSV file was not created"
fi
